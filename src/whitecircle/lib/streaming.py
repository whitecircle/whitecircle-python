import asyncio
import contextlib
import inspect
import json
import time
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Iterable, Iterator, Mapping
from typing import Any, cast

import httpx2
from httpx2.websockets import (
    AsyncWebSocketSession,
    HTTPXWSException,
    WebSocketDisconnect,
    WebSocketInvalidTypeReceived,
    WebSocketNetworkError,
    WebSocketSession,
    WebSocketUpgradeError,
)
from wsproto.utilities import LocalProtocolError

from .._base_client import AsyncAPIClient, SyncAPIClient
from .._exceptions import (
    APIConnectionError,
    APITimeoutError,
    StreamClosedError,
    StreamError,
    WhiteCircleError,
    make_status_error,
)
from .._models import prepare_body
from .._types import Timeout
from ..types.streaming import StreamCheck, StreamCompleted, StreamMessage, StreamReady, StreamResult, StreamWarning

__all__ = ["AsyncCheckedStream", "AsyncEventStream", "CheckedStream", "EventStream"]

_PATH = "/api/event/stream"
# The server rejects chunks over 16 KiB of UTF-8.
_SPLIT_BYTES = 15 * 1024
# A flagged check lists every violated Policy, which can pass httpx2's 64 KiB default and close the stream.
_MAX_MESSAGE_BYTES = 1024 * 1024


def _split(text: str) -> list[str]:
    data = text.encode()
    pieces: list[str] = []
    start = 0
    while start < len(data):
        end = min(start + _SPLIT_BYTES, len(data))
        while end < len(data) and data[end] & 0xC0 == 0x80:  # a UTF-8 continuation byte: don't cut there
            end -= 1
        pieces.append(data[start:end].decode())
        start = end
    return pieces


def _frame(message: Mapping[str, Any]) -> str:
    return json.dumps(message, ensure_ascii=False)


class _Protocol:
    def __init__(self, **start: object) -> None:
        self.start = _frame(prepare_body({"type": "start", **start}))
        self.result = StreamResult()
        self.done = False
        self._finish_sent = False
        self._chunks: list[str] = []  # chunk id n is self._chunks[n - 1]
        self._ignored: set[int] = set()
        self._released = 0

    def appends(self, content: str) -> list[str]:
        if self.done or self._finish_sent:
            return []
        frames: list[str] = []
        for piece in _split(content):
            self._chunks.append(piece)
            frames.append(_frame({"type": "append", "chunk_id": len(self._chunks), "content": piece}))
        return frames

    def finish(self) -> str | None:
        if self.done or self._finish_sent:
            return None
        self._finish_sent = True
        return _frame({"type": "finish"})

    def handle(self, text: str) -> StreamMessage | None:
        try:
            data: object = json.loads(text)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise self.invalid_frame("The server sent a frame that is not a JSON object.")
        data = cast(dict[str, Any], data)
        kind = data.get("type")
        if kind == "error":
            self.done = True
            raise StreamError(str(data.get("code")), data.get("message"))
        if kind == "ready":
            ready = StreamReady.model_validate(data)
            self.result.internal_event_id = ready.internal_event_id
            return ready
        if kind == "check":
            check = StreamCheck.model_validate(data)
            if check.flagged:
                self.result.policies = check.policies
            else:
                check.released_text = self._release_through(check.last_chunk_id)
                self.result.released_text += check.released_text
            return check
        if kind == "warning":
            warning = StreamWarning.model_validate(data)
            self.result.warnings.append(warning)
            if isinstance(warning.chunk_id, int):
                self._ignored.add(warning.chunk_id)
            return warning
        if kind == "completed":
            completed = StreamCompleted.model_validate(data)
            self.done = True
            self.result.outcome = completed.code
            return completed
        return None

    def _release_through(self, last_chunk_id: int | str) -> str:
        if not isinstance(last_chunk_id, int):
            return ""
        end = min(last_chunk_id, len(self._chunks))
        text = "".join(
            chunk
            for chunk_id, chunk in enumerate(self._chunks[self._released : end], self._released + 1)
            if chunk_id not in self._ignored
        )
        self._released = max(self._released, end)
        return text

    def invalid_frame(self, message: str) -> StreamError:
        self.done = True
        return StreamError("invalid_frame", message)

    def closed(self, close_code: int | None) -> StreamClosedError:
        self.done = True
        return StreamClosedError(
            "The stream closed without `completed` or `error`; text that was not released was not checked.",
            close_code=close_code,
        )


def _connect_error(error: Exception, url: str) -> Exception:
    request = httpx2.Request("GET", url)
    if isinstance(error, WebSocketUpgradeError):
        refused = error.response
        response = httpx2.Response(
            refused.status_code,
            headers={"content-type": refused.headers.get("content-type", "")},
            # httpx2 closes a refused upgrade's network response unread, so only an in-memory body survives.
            content=refused.content if refused.is_stream_consumed else b"",
            request=request,
        )
        return make_status_error(response)
    if isinstance(error, httpx2.TimeoutException):
        return APITimeoutError(request)
    return APIConnectionError(request)


def _released_text(message: StreamMessage) -> str:
    return message.released_text if isinstance(message, StreamCheck) else ""


def _not_open() -> WhiteCircleError:
    return WhiteCircleError("The stream is not open; use it with `with` or call connect().")


def _ready_deadline(timeout: Timeout) -> float | None:
    read = timeout.read if isinstance(timeout, httpx2.Timeout) else timeout
    return None if read is None else time.monotonic() + read


def _remaining(deadline: float | None, url: str) -> float | None:
    if deadline is None:
        return None
    left = deadline - time.monotonic()
    if left <= 0:
        raise APITimeoutError(httpx2.Request("GET", url))
    return left


class EventStream:
    def __init__(
        self,
        client: SyncAPIClient,
        *,
        environment_id: str,
        run_id: str | None = None,
        external_session_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> None:
        self._client = client
        self._protocol = _Protocol(
            environment_id=environment_id, run_id=run_id, external_session_id=external_session_id, metadata=metadata
        )
        self._stack = contextlib.ExitStack()
        self._ws: WebSocketSession | None = None

    @property
    def result(self) -> StreamResult:
        return self._protocol.result

    @property
    def done(self) -> bool:
        return self._protocol.done

    def connect(self) -> "EventStream":
        """Open the WebSocket, send ``start`` and wait for ``ready``."""
        url = self._client.websocket_url(_PATH)
        try:
            self._ws = self._stack.enter_context(
                self._client._client.websocket(
                    url,
                    headers=self._client._headers(),
                    timeout=self._client.timeout,
                    max_message_size_bytes=_MAX_MESSAGE_BYTES,
                )
            )
        except (WebSocketUpgradeError, httpx2.TransportError) as error:
            raise _connect_error(error, url) from error
        try:
            self._send(self._protocol.start)
            deadline = _ready_deadline(self._client.timeout)
            while not self.done and self.result.internal_event_id is None:
                if self.receive(timeout=_remaining(deadline, url)) is None and not self.done:
                    raise APITimeoutError(httpx2.Request("GET", url))
        except BaseException:
            self.close()
            raise
        return self

    def close(self) -> None:
        self._ws = None
        self._stack.close()

    def __enter__(self) -> "EventStream":
        return self.connect()

    def __exit__(self, *_: object) -> None:
        self.close()

    def append(self, content: str) -> None:
        """Send reply text; longer text is split into several chunks. Ignored once the stream ended."""
        for frame in self._protocol.appends(content):
            self._send(frame)

    def finish(self) -> None:
        frame = self._protocol.finish()
        if frame is not None:
            self._send(frame)

    def receive(self, timeout: float | None = None) -> StreamMessage | None:
        """The next message; ``None`` on timeout or once the stream ended. ``timeout=0`` never blocks.

        Raises :class:`StreamError` on an ``error`` message and :class:`StreamClosedError` when the
        connection closes without ``completed`` or ``error``.
        """
        if self._ws is None:
            raise _not_open()
        deadline = None if timeout is None or timeout <= 0 else time.monotonic() + timeout
        while not self.done:
            if deadline is None:
                wait = timeout
            else:
                wait = deadline - time.monotonic()
                if wait <= 0:
                    return None
            try:
                text = self._ws.receive_text(wait)
            except TimeoutError:
                return None
            except WebSocketDisconnect as error:
                raise self._protocol.closed(error.code) from error
            except WebSocketNetworkError as error:
                raise self._protocol.closed(None) from error
            except WebSocketInvalidTypeReceived as error:
                raise self._protocol.invalid_frame("The server sent a non-text WebSocket frame.") from error
            message = self._protocol.handle(text)
            if message is not None:
                return message
        return None

    def __iter__(self) -> Iterator[StreamMessage]:
        while (message := self.receive()) is not None:
            yield message

    def _send(self, frame: str) -> None:
        if self._ws is None:
            raise _not_open()
        with contextlib.suppress(WebSocketNetworkError, LocalProtocolError):
            # The server already ended the stream; receive() reports how.
            self._ws.send_text(frame)


class AsyncEventStream:
    def __init__(
        self,
        client: AsyncAPIClient,
        *,
        environment_id: str,
        run_id: str | None = None,
        external_session_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> None:
        self._client = client
        self._protocol = _Protocol(
            environment_id=environment_id, run_id=run_id, external_session_id=external_session_id, metadata=metadata
        )
        self._stack = contextlib.AsyncExitStack()
        self._ws: AsyncWebSocketSession | None = None
        self._pending: asyncio.Task[str] | None = None

    @property
    def result(self) -> StreamResult:
        return self._protocol.result

    @property
    def done(self) -> bool:
        return self._protocol.done

    async def connect(self) -> "AsyncEventStream":
        """Open the WebSocket, send ``start`` and wait for ``ready``."""
        url = self._client.websocket_url(_PATH)
        try:
            self._ws = await self._stack.enter_async_context(
                self._client._client.websocket(
                    url,
                    headers=self._client._headers(),
                    timeout=self._client.timeout,
                    max_message_size_bytes=_MAX_MESSAGE_BYTES,
                )
            )
        except (WebSocketUpgradeError, httpx2.TransportError) as error:
            raise _connect_error(error, url) from error
        try:
            await self._send(self._protocol.start)
            deadline = _ready_deadline(self._client.timeout)
            while not self.done and self.result.internal_event_id is None:
                if await self.receive(timeout=_remaining(deadline, url)) is None and not self.done:
                    raise APITimeoutError(httpx2.Request("GET", url))
        except BaseException:
            await self.close()
            raise
        return self

    async def close(self) -> None:
        self._ws = None
        if self._pending is not None:
            self._pending.cancel()
            with contextlib.suppress(asyncio.CancelledError, HTTPXWSException):
                await self._pending
            self._pending = None
        await self._stack.aclose()

    async def __aenter__(self) -> "AsyncEventStream":
        return await self.connect()

    async def __aexit__(self, *_: object) -> None:
        # Exit the session without the exception: httpx2 would wrap it in an ExceptionGroup.
        await self.close()

    async def append(self, content: str) -> None:
        """Send reply text; longer text is split into several chunks. Ignored once the stream ended."""
        for frame in self._protocol.appends(content):
            await self._send(frame)

    async def finish(self) -> None:
        frame = self._protocol.finish()
        if frame is not None:
            await self._send(frame)

    async def receive(self, timeout: float | None = None) -> StreamMessage | None:
        """The next message; ``None`` on timeout or once the stream ended. ``timeout=0`` never blocks.

        Raises :class:`StreamError` on an ``error`` message and :class:`StreamClosedError` when the
        connection closes without ``completed`` or ``error``.
        """
        if self._ws is None:
            raise _not_open()
        deadline = None if timeout is None or timeout <= 0 else time.monotonic() + timeout
        while not self.done:
            if deadline is None:
                wait = timeout
            else:
                wait = deadline - time.monotonic()
                if wait <= 0:
                    return None
            # httpx2's async receive(timeout=0) always times out, so one read task outlives timeouts instead.
            if self._pending is None:
                self._pending = asyncio.create_task(self._ws.receive_text())
            done, _ = await asyncio.wait({self._pending}, timeout=wait)
            if not done:
                return None
            read, self._pending = self._pending, None
            try:
                text = read.result()
            except WebSocketDisconnect as error:
                raise self._protocol.closed(error.code) from error
            except WebSocketNetworkError as error:
                raise self._protocol.closed(None) from error
            except WebSocketInvalidTypeReceived as error:
                raise self._protocol.invalid_frame("The server sent a non-text WebSocket frame.") from error
            message = self._protocol.handle(text)
            if message is not None:
                return message
        return None

    async def __aiter__(self) -> AsyncIterator[StreamMessage]:
        while (message := await self.receive()) is not None:
            yield message

    async def _send(self, frame: str) -> None:
        if self._ws is None:
            raise _not_open()
        with contextlib.suppress(WebSocketNetworkError, LocalProtocolError):
            # The server already ended the stream; receive() reports how.
            await self._ws.send_text(frame)


class CheckedStream:
    """Sends ``tokens`` through ``stream`` and yields only released text.

    Stops and closes ``tokens`` when a batch is flagged. A :class:`StreamError` or
    :class:`StreamClosedError` means the reply was not fully checked: retry the whole reply.
    """

    def __init__(self, stream: EventStream, tokens: Iterable[str]) -> None:
        self._stream = stream
        self._tokens = tokens

    @property
    def result(self) -> StreamResult:
        return self._stream.result

    def __iter__(self) -> Iterator[str]:
        exhausted = False
        try:
            with self._stream as stream:
                for token in self._tokens:
                    stream.append(token)
                    while (message := stream.receive(timeout=0)) is not None:
                        if text := _released_text(message):
                            yield text
                    if stream.done:
                        break
                else:
                    exhausted = True
                stream.finish()
                for message in stream:
                    if text := _released_text(message):
                        yield text
        finally:
            if not exhausted and (close := getattr(self._tokens, "close", None)) is not None:
                close()


async def _as_async(tokens: AsyncIterable[str] | Iterable[str]) -> AsyncGenerator[str]:
    if isinstance(tokens, AsyncIterable):
        async for token in tokens:
            yield token
    else:
        for token in tokens:
            yield token


async def _close_tokens(tokens: object) -> None:
    if (aclose := getattr(tokens, "aclose", None)) is not None:
        await aclose()
    # A sync iterable's close() returns nothing; an async one, such as a model SDK's stream, must be awaited.
    elif (close := getattr(tokens, "close", None)) is not None and inspect.isawaitable(closing := close()):
        await closing


class AsyncCheckedStream:
    """Sends ``tokens`` through ``stream`` and yields only released text. See :class:`CheckedStream`."""

    def __init__(self, stream: AsyncEventStream, tokens: AsyncIterable[str] | Iterable[str]) -> None:
        self._stream = stream
        self._tokens = tokens

    @property
    def result(self) -> StreamResult:
        return self._stream.result

    async def __aiter__(self) -> AsyncIterator[str]:
        tokens = _as_async(self._tokens)
        exhausted = False
        try:
            async with self._stream as stream:
                async for token in tokens:
                    await stream.append(token)
                    while (message := await stream.receive(timeout=0)) is not None:
                        if text := _released_text(message):
                            yield text
                    if stream.done:
                        break
                else:
                    exhausted = True
                await stream.finish()
                async for message in stream:
                    if text := _released_text(message):
                        yield text
        finally:
            await tokens.aclose()
            if not exhausted:
                await _close_tokens(self._tokens)
