import asyncio
import contextlib
import json
import socket
import threading
import time
from collections.abc import AsyncGenerator, AsyncIterator, Iterator, MutableMapping
from typing import Any, Literal

import httpx2
import pytest
import wsproto
import wsproto.connection
import wsproto.events
from httpx2.websockets import ASGIWebSocketTransport

from whitecircle import (
    APITimeoutError,
    AsyncWhiteCircle,
    AuthenticationError,
    StreamClosedError,
    StreamError,
    WhiteCircle,
    WhiteCircleError,
)
from whitecircle.lib.streaming import AsyncCheckedStream, AsyncEventStream, CheckedStream, EventStream
from whitecircle.types.streaming import StreamMessage, StreamResult

from .conftest import API_KEY, ENVIRONMENT_ID

Mode = Literal["sync", "async"]
# ("recv", n) reads n client messages, ("send", message) sends one as JSON, ("raw", text) sends text as is,
# ("close", code) closes the socket.
Step = tuple[str, Any]

READY = ("send", {"type": "ready", "internal_event_id": "evt_1"})
FINISHED = ("send", {"type": "completed", "code": "finish"})
# The server closes right after a terminal message, often while the client is still appending.
CLOSE = ("close", 1000)


def check(last_chunk_id: int, flagged: bool = False) -> Step:
    policies = [{"id": "pol_1", "flagged": True, "name": "PII"}] if flagged else []
    return ("send", {"type": "check", "flagged": flagged, "last_chunk_id": last_chunk_id, "policies": policies})


class Server:
    def __init__(self, *script: Step, status: int = 101) -> None:
        self.script = script
        self.status = status
        self.received: list[dict[str, Any]] = []
        self.headers = httpx2.Headers()
        self.path = ""
        self.closed = False
        self.close_sent = False

    def serve(self, sock: socket.socket) -> None:
        connection = wsproto.connection.Connection(wsproto.ConnectionType.SERVER)
        events: list[wsproto.events.Event] = []

        def next_event() -> wsproto.events.Event | None:
            while not events:
                data = sock.recv(65536)
                if not data:
                    return None
                connection.receive_data(data)
                events.extend(connection.events())
            return events.pop(0)

        def receive_text() -> str | None:
            text = ""
            while (event := next_event()) is not None:
                if isinstance(event, wsproto.events.Ping):
                    sock.sendall(connection.send(event.response()))
                elif isinstance(event, wsproto.events.TextMessage):
                    text += event.data
                    if event.message_finished:
                        return text
                elif isinstance(event, wsproto.events.CloseConnection):
                    if connection.state == wsproto.connection.ConnectionState.REMOTE_CLOSING:
                        sock.sendall(connection.send(event.response()))
                    return None
            return None

        with sock, contextlib.suppress(OSError):  # the client may close early (e.g. connect timeout)
            for step, arg in self.script:
                if step == "recv":
                    for _ in range(arg):
                        text = receive_text()
                        assert text is not None
                        self.received.append(json.loads(text))
                elif step == "send":
                    sock.sendall(connection.send(wsproto.events.TextMessage(json.dumps(arg))))
                elif step == "raw":
                    sock.sendall(connection.send(wsproto.events.TextMessage(arg)))
                elif step == "bytes":
                    sock.sendall(connection.send(wsproto.events.BytesMessage(arg)))
                elif step == "sleep":
                    time.sleep(arg)
                else:
                    sock.sendall(connection.send(wsproto.events.CloseConnection(arg)))
                    self.close_sent = True
                    break
            while receive_text() is not None:
                pass
        self.closed = True

    async def app(self, scope: MutableMapping[str, Any], receive: Any, send: Any) -> None:
        self.headers = httpx2.Headers([(k.decode(), v.decode()) for k, v in scope["headers"]])
        self.path = scope["path"]
        await receive()
        if self.status != 101:
            await send(
                {
                    "type": "websocket.http.response.start",
                    "status": self.status,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "websocket.http.response.body", "body": b'{"error": "Invalid API key"}'})
            return
        await send({"type": "websocket.accept"})
        try:
            for step, arg in self.script:
                if step == "recv":
                    for _ in range(arg):
                        message = await receive()
                        self.received.append(json.loads(message["text"]))
                elif step == "send":
                    await send({"type": "websocket.send", "text": json.dumps(arg)})
                elif step == "raw":
                    await send({"type": "websocket.send", "text": arg})
                elif step == "bytes":
                    await send({"type": "websocket.send", "bytes": arg})
                elif step == "sleep":
                    await asyncio.sleep(arg)
                else:
                    await send({"type": "websocket.close", "code": arg, "reason": ""})
                    self.close_sent = True
                    return
            while (await receive())["type"] != "websocket.disconnect":
                pass
        except Exception:
            pass
        finally:
            self.closed = True

    async def wait_for(self, flag: Literal["closed", "close_sent"]) -> None:
        for _ in range(200):
            if getattr(self, flag):
                return
            await asyncio.sleep(0.01)
        raise AssertionError(f"timed out waiting for {flag}")


class _SocketStream:
    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        try:
            return self.sock.recv(max_bytes)
        except OSError:
            return b""

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        with contextlib.suppress(OSError):  # a dead socket shows up as end of stream on the next read
            self.sock.sendall(buffer)

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()


class SocketTransport(httpx2.BaseTransport):
    """Hands the sync client one end of a socket pair with ``Server`` on the other, already upgraded."""

    def __init__(self, server: Server) -> None:
        self.server = server

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        self.server.headers = request.headers
        self.server.path = request.url.path
        if self.server.status != 101:
            return httpx2.Response(self.server.status, json={"error": "Invalid API key"})
        client_end, server_end = socket.socketpair()
        server_end.settimeout(5)
        threading.Thread(target=self.server.serve, args=(server_end,), daemon=True).start()
        return httpx2.Response(101, extensions={"network_stream": _SocketStream(client_end)})


@pytest.fixture(params=["sync", "async"])
def mode(request: pytest.FixtureRequest) -> Mode:
    return request.param


def async_http(server: Server) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=ASGIWebSocketTransport(server.app))


async def checked(mode: Mode, server: Server, tokens: Iterator[str]) -> tuple[list[str], StreamResult]:
    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server)) as sync_http:
            sync_client = WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http)
            reply = CheckedStream(EventStream(sync_client, environment_id=ENVIRONMENT_ID), tokens)
            return list(reply), reply.result
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        async_reply = AsyncCheckedStream(AsyncEventStream(client, environment_id=ENVIRONMENT_ID), tokens)
        try:
            return [text async for text in async_reply], async_reply.result
        except WhiteCircleError as error:
            failure = error  # raised outside, or the ASGI transport's task group wraps it in an ExceptionGroup
    raise failure


async def low_level(mode: Mode, server: Server, chunks: list[str], **start: Any) -> list[StreamMessage]:
    """Open a stream, append ``chunks``, finish and collect every message after ``ready``."""
    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server)) as sync_http:
            sync_client = WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http)
            with EventStream(sync_client, environment_id=ENVIRONMENT_ID, **start) as stream:
                for chunk in chunks:
                    stream.append(chunk)
                stream.finish()
                return list(stream)
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        async with AsyncEventStream(client, environment_id=ENVIRONMENT_ID, **start) as async_stream:
            for chunk in chunks:
                await async_stream.append(chunk)
            await async_stream.finish()
            return [message async for message in async_stream]


async def test_release_watermark_skips_warned_chunks(mode: Mode) -> None:
    warning = {"type": "warning", "code": "invalid_chunk_id", "chunk_id": 2}
    server = Server(("recv", 1), READY, ("recv", 4), check(1), ("send", warning), check(3), FINISHED)

    messages = await low_level(
        mode, server, ["Hello ", "bad", "world"], external_session_id="conv_1", metadata={"lang": None}
    )

    assert server.path == "/api/event/stream"
    assert server.headers["authorization"] == f"Bearer {API_KEY}"
    assert server.headers["whitecircle-version"] == "2026-06-01"
    assert server.received == [
        {
            "type": "start",
            "environment_id": ENVIRONMENT_ID,
            "external_session_id": "conv_1",
            "metadata": {"lang": None},
        },
        {"type": "append", "chunk_id": 1, "content": "Hello "},
        {"type": "append", "chunk_id": 2, "content": "bad"},
        {"type": "append", "chunk_id": 3, "content": "world"},
        {"type": "finish"},
    ]
    assert [getattr(m, "released_text", None) for m in messages] == ["Hello ", None, "world", None]


async def test_append_splits_on_character_boundaries(mode: Mode) -> None:
    text = "a" + "é" * 20_000
    server = Server(("recv", 1), READY, ("recv", 4), check(3), FINISHED)

    await low_level(mode, server, [text])

    pieces = [m["content"] for m in server.received if m["type"] == "append"]
    assert [m["chunk_id"] for m in server.received if m["type"] == "append"] == [1, 2, 3]
    assert "".join(pieces) == text
    assert all(len(piece.encode()) <= 15 * 1024 for piece in pieces)


async def test_checked_stream_yields_released_text(mode: Mode) -> None:
    server = Server(("recv", 1), READY, ("recv", 4), check(3), FINISHED)

    released, result = await checked(mode, server, iter(["Hi", " there", "!"]))

    assert "".join(released) == "Hi there!"
    assert result.outcome == "finish"
    assert result.released_text == "Hi there!"
    assert result.internal_event_id == "evt_1"


async def test_flagged_batch_stops_and_closes_tokens(mode: Mode) -> None:
    produced = 0
    closed = False

    def tokens() -> Iterator[str]:
        nonlocal produced, closed
        try:
            for produced in range(100_000):
                yield f"t{produced} "
        finally:
            closed = True

    flagged = ("send", {"type": "completed", "code": "flagged"})
    server = Server(("recv", 1), READY, ("recv", 2), check(1), check(2, flagged=True), flagged, CLOSE)

    released, result = await checked(mode, server, tokens())

    assert released == ["t0 "]
    assert result.flagged
    assert [p.id for p in result.policies] == ["pol_1"]
    assert closed
    assert produced < 99_999  # the verdict was read while appending, not after the whole reply


@pytest.mark.parametrize(("code", "retryable"), [("capacity", True), ("rate_limited", True), ("forbidden", False)])
async def test_error_message_raises_stream_error(mode: Mode, code: str, retryable: bool) -> None:
    error = {"type": "error", "code": code, "message": "no"}
    server = Server(("recv", 1), READY, ("recv", 1), ("send", error), CLOSE)

    with pytest.raises(StreamError) as raised:
        await checked(mode, server, iter(["Hi"]))

    assert raised.value.code == code
    assert raised.value.message == "no"
    assert raised.value.retryable is retryable


@pytest.mark.parametrize("frame", ["not json", "[1, 2]"])
async def test_malformed_frame_raises_stream_error(mode: Mode, frame: str) -> None:
    server = Server(("recv", 1), READY, ("recv", 1), ("raw", frame), CLOSE)

    with pytest.raises(StreamError) as raised:
        await checked(mode, server, iter(["Hi"]))

    assert raised.value.code == "invalid_frame"
    assert not raised.value.retryable


async def test_error_before_ready_raises_on_connect(mode: Mode) -> None:
    server = Server(("recv", 1), ("send", {"type": "error", "code": "payment_required"}))

    with pytest.raises(StreamError, match="payment_required"):
        await checked(mode, server, iter(["Hi"]))


async def test_connect_closes_the_socket_when_start_fails(mode: Mode) -> None:
    server = Server(("recv", 1), ("send", {"type": "error", "code": "forbidden"}))

    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server)) as sync_http:
            sync_client = WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http)
            stream = EventStream(sync_client, environment_id=ENVIRONMENT_ID)
            with pytest.raises(StreamError, match="forbidden"):
                stream.connect()
            await server.wait_for("closed")
        return
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        async_stream = AsyncEventStream(client, environment_id=ENVIRONMENT_ID)
        with pytest.raises(StreamError, match="forbidden"):
            await async_stream.connect()
        await server.wait_for("closed")


async def test_close_without_terminal_message_raises(mode: Mode) -> None:
    server = Server(("recv", 1), READY, ("recv", 1), ("close", 1011))

    with pytest.raises(StreamClosedError) as raised:
        await checked(mode, server, iter(["Hi"]))

    assert raised.value.close_code == 1011


async def test_sending_after_the_server_closed_reports_the_close(mode: Mode) -> None:
    server = Server(("recv", 1), READY, ("close", 1011))

    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server)) as sync_http:
            sync_client = WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http)
            with EventStream(sync_client, environment_id=ENVIRONMENT_ID) as stream:
                await server.wait_for("close_sent")
                await asyncio.sleep(0.05)
                stream.append("late")
                stream.finish()
                with pytest.raises(StreamClosedError) as raised:
                    stream.receive()
    else:
        async with async_http(server) as http_client:
            client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
            async with AsyncEventStream(client, environment_id=ENVIRONMENT_ID) as async_stream:
                await server.wait_for("close_sent")
                await asyncio.sleep(0.05)
                await async_stream.append("late")
                await async_stream.finish()
                with pytest.raises(StreamClosedError) as raised:
                    await async_stream.receive()

    assert raised.value.close_code == 1011


async def test_refused_upgrade_raises_status_error(mode: Mode) -> None:
    with pytest.raises(AuthenticationError, match="Invalid API key"):
        await checked(mode, Server(status=401), iter(["Hi"]))


async def test_async_token_source() -> None:
    async def tokens() -> AsyncIterator[str]:
        yield "a"
        yield "b"

    server = Server(("recv", 1), READY, ("recv", 3), check(2), FINISHED)
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        reply = AsyncCheckedStream(AsyncEventStream(client, environment_id=ENVIRONMENT_ID), tokens())
        assert [text async for text in reply] == ["ab"]


async def test_append_after_close_raises_not_open(mode: Mode) -> None:
    server = Server(("recv", 1), READY)
    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server)) as sync_http:
            sync_client = WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http)
            with EventStream(sync_client, environment_id=ENVIRONMENT_ID) as stream:
                pass
            with pytest.raises(WhiteCircleError, match="not open"):
                stream.append("late")
        return
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        async with AsyncEventStream(client, environment_id=ENVIRONMENT_ID) as async_stream:
            pass
        with pytest.raises(WhiteCircleError, match="not open"):
            await async_stream.append("late")


async def test_binary_frame_raises_stream_error(mode: Mode) -> None:
    server = Server(("recv", 1), READY, ("recv", 1), ("bytes", b"\x00\x01"), CLOSE)

    with pytest.raises(StreamError) as raised:
        await checked(mode, server, iter(["Hi"]))

    assert raised.value.code == "invalid_frame"
    assert not raised.value.retryable


async def test_connect_times_out_waiting_for_ready(mode: Mode) -> None:
    server = Server(("recv", 1))
    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server)) as sync_http:
            sync_client = WhiteCircle(
                api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http, timeout=0.05
            )
            with pytest.raises(APITimeoutError):
                EventStream(sync_client, environment_id=ENVIRONMENT_ID).connect()
            await server.wait_for("closed")
        return
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client, timeout=0.05)
        with pytest.raises(APITimeoutError):
            await AsyncEventStream(client, environment_id=ENVIRONMENT_ID).connect()
        await server.wait_for("closed")


async def test_connect_deadline_survives_ignored_frames(mode: Mode) -> None:
    server = Server(
        ("recv", 1),
        ("sleep", 0.04),
        ("send", {"type": "unknown_future_frame"}),
        ("sleep", 0.04),
        READY,
    )
    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server)) as sync_http:
            sync_client = WhiteCircle(
                api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http, timeout=0.06
            )
            with pytest.raises(APITimeoutError):
                EventStream(sync_client, environment_id=ENVIRONMENT_ID).connect()
            await server.wait_for("closed")
        return
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client, timeout=0.06)
        with pytest.raises(APITimeoutError):
            await AsyncEventStream(client, environment_id=ENVIRONMENT_ID).connect()
        await server.wait_for("closed")


async def test_client_events_stream_and_check_stream_wiring(mode: Mode) -> None:
    server1 = Server(("recv", 1), READY, ("recv", 2), check(1), FINISHED)
    server2 = Server(("recv", 1), READY, ("recv", 2), check(1), FINISHED)

    if mode == "sync":
        with httpx2.Client(transport=SocketTransport(server1)) as sync_http:
            sync_client = WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http)
            with sync_client.events.stream(external_session_id="conv_1") as stream:
                stream.append("Hi")
                stream.finish()
                assert [msg.type for msg in stream] == ["check", "completed"]
        with httpx2.Client(transport=SocketTransport(server2)) as sync_http:
            sync_client = WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=sync_http)
            reply = sync_client.events.check_stream(iter(["Hi"]), external_session_id="conv_1")
            assert list(reply) == ["Hi"]
            assert reply.result.outcome == "finish"
        return

    async with async_http(server1) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        async with client.events.stream(external_session_id="conv_1") as async_stream:
            await async_stream.append("Hi")
            await async_stream.finish()
            assert [msg.type async for msg in async_stream] == ["check", "completed"]
    async with async_http(server2) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        async_reply = client.events.check_stream(iter(["Hi"]), external_session_id="conv_1")
        assert [text async for text in async_reply] == ["Hi"]
        assert async_reply.result.outcome == "finish"


async def test_async_checked_stream_closes_async_generator_when_flagged() -> None:
    produced = 0
    closed = False

    async def tokens() -> AsyncGenerator[str]:
        nonlocal produced, closed
        try:
            for produced in range(100_000):
                yield f"t{produced} "
        finally:
            closed = True

    flagged = ("send", {"type": "completed", "code": "flagged"})
    server = Server(("recv", 1), READY, ("recv", 2), check(1), check(2, flagged=True), flagged, CLOSE)
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        reply = client.events.check_stream(tokens())
        released = [text async for text in reply]
        assert released == ["t0 "]
        assert reply.result.flagged
        assert closed
        assert produced < 99_999


async def test_async_checked_stream_awaits_async_close_when_flagged() -> None:
    class Tokens:
        """A token source closed with `async def close()` and no `aclose()`, like Anthropic's `AsyncStream`."""

        closed = False

        async def __aiter__(self) -> AsyncIterator[str]:
            for number in range(100_000):
                yield f"t{number} "

        async def close(self) -> None:
            self.closed = True

    tokens = Tokens()
    flagged = ("send", {"type": "completed", "code": "flagged"})
    server = Server(("recv", 1), READY, ("recv", 2), check(1), check(2, flagged=True), flagged, CLOSE)
    async with async_http(server) as http_client:
        client = AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)
        reply = client.events.check_stream(tokens)
        assert [text async for text in reply] == ["t0 "]
        assert reply.result.flagged
        assert tokens.closed
