import enum
import json
import logging
import pickle
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

import whitecircle
from whitecircle import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncWhiteCircle,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    InternalServerError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
    WhiteCircle,
    WhiteCircleError,
    omit,
)
from whitecircle._base_client import path_param
from whitecircle._logs import SensitiveHeadersFilter, logger, setup_logging
from whitecircle._models import BaseModel, prepare_body
from whitecircle._types import null

from .conftest import API_KEY, MockAPI


def make_client(api: MockAPI, **kwargs: Any) -> WhiteCircle:
    http_client = httpx2.Client(transport=httpx2.MockTransport(api.handler))
    return WhiteCircle(api_key=API_KEY, environment_id="env_test", http_client=http_client, **kwargs)


def test_missing_api_key_raises() -> None:
    with pytest.raises(WhiteCircleError, match="WHITECIRCLE_API_KEY"):
        WhiteCircle()


def test_arguments_beat_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WHITECIRCLE_API_KEY", "wceu-from-env")
    monkeypatch.setenv("WHITECIRCLE_ENVIRONMENT_ID", "env_from_env")
    monkeypatch.setenv("WHITECIRCLE_REGION", "eu")
    from_env = WhiteCircle()
    assert (from_env.api_key, from_env.environment_id, from_env.region) == ("wceu-from-env", "env_from_env", "eu")

    explicit = WhiteCircle(api_key="wceu-arg", environment_id="env_arg", region="us")
    assert (explicit.api_key, explicit.environment_id, explicit.region) == ("wceu-arg", "env_arg", "us")
    assert str(explicit.base_url) == "https://us.whitecircle.com"


def test_base_url_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WHITECIRCLE_BASE_URL", "https://env.example.com")
    monkeypatch.setenv("WHITECIRCLE_REGION", "us")
    assert str(WhiteCircle(api_key="wceu-k").base_url) == "https://env.example.com"
    assert str(WhiteCircle(api_key="wceu-k", region="eu").base_url) == "https://eu.whitecircle.com"
    custom = WhiteCircle(api_key="wceu-k", region="eu", base_url="https://proxy.example.com/wc/")
    assert str(custom.base_url) == "https://proxy.example.com/wc"
    assert custom.region is None


@pytest.mark.parametrize(
    ("api_key", "region"),
    [("wceu-abc", "eu"), ("wceu_ag_abc", "eu"), ("wc-abc", "us"), ("wc_ag_abc", "us")],
)
def test_region_from_key_prefix(api_key: str, region: str) -> None:
    client = WhiteCircle(api_key=api_key)
    assert client.region == region
    assert str(client.base_url) == f"https://{region}.whitecircle.com"


def test_unknown_key_prefix_needs_an_explicit_region() -> None:
    with pytest.raises(WhiteCircleError, match="region"):
        WhiteCircle(api_key="temp-abc")
    assert WhiteCircle(api_key="temp-abc", region="us").region == "us"


def test_unknown_region_raises() -> None:
    with pytest.raises(WhiteCircleError, match="Unknown region"):
        WhiteCircle(api_key="wceu-abc", region="ap")


def test_negative_max_retries() -> None:
    with pytest.raises(ValueError, match="max_retries"):
        WhiteCircle(api_key=API_KEY, max_retries=-1)


def test_environment_is_required_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    client = WhiteCircle(api_key=API_KEY)
    with pytest.raises(ValueError, match="environment_id is required"):
        client._environment(None)
    assert client._environment(None, required=False) is None
    assert client._environment("env_call") == "env_call"
    assert client.copy(environment_id="env_default")._environment(None) == "env_default"


def test_websocket_url() -> None:
    assert WhiteCircle(api_key="wc-k").websocket_url("/api/event/stream") == "wss://us.whitecircle.com/api/event/stream"
    local = WhiteCircle(api_key="wc-k", base_url="http://127.0.0.1:8080")
    assert local.websocket_url("/api/event/stream") == "ws://127.0.0.1:8080/api/event/stream"


def test_default_headers(client: WhiteCircle, api: MockAPI) -> None:
    api.json(body={"ok": True})
    assert client.request("GET", "/api/usage") == {"ok": True}
    headers = api.last.headers
    assert headers["authorization"] == f"Bearer {API_KEY}"
    assert headers["whitecircle-version"] == "2026-06-01"
    assert headers["user-agent"] == f"whitecircle-python/{whitecircle.__version__}"
    assert headers["accept"] == "application/json"
    assert str(api.last.url) == "https://eu.whitecircle.com/api/usage"


def test_custom_and_per_request_headers(api: MockAPI) -> None:
    client = make_client(api, default_headers={"X-Team": "a"})
    api.json(body={})
    client.request("GET", "/api/usage", headers={"x-team": "b", "Accept": omit})
    assert api.last.headers["x-team"] == "b"
    assert api.last.headers["accept"] == "*/*"  # the SDK's header removed, the transport default left


def test_body_and_params_are_prepared(client: WhiteCircle, api: MockAPI) -> None:
    api.json(body=[])
    client.request("GET", "/api/run/graph", params={"run_id": "run_1", "limit": None, "after": omit})
    assert dict(api.last.url.params) == {"run_id": "run_1"}

    api.json(body={})
    client.request("POST", "/api/condition/create", body={"name": "n", "description": None, "state": omit})
    assert api.last_json() == {"name": "n"}
    assert api.last.headers["content-type"] == "application/json"


def test_base_url_path_prefix_is_kept(api: MockAPI) -> None:
    client = make_client(api, base_url="https://proxy.example.com/wc/")
    api.json(body={})
    client.request("GET", "/api/usage")
    assert str(api.last.url) == "https://proxy.example.com/wc/api/usage"


def test_cast_to_validates_the_body(client: WhiteCircle, api: MockAPI) -> None:
    class Thing(BaseModel):
        id: str

    api.json(body={"id": "t1", "new_field": 1})
    thing = client.request("GET", "/api/thing", cast_to=Thing)
    assert thing.id == "t1"
    assert thing.model_extra == {"new_field": 1}

    api.json(body=[{"id": "a"}, {"id": "b"}])
    assert [t.id for t in client.request("GET", "/api/things", cast_to=list[Thing])] == ["a", "b"]


def test_redirects_are_not_followed(client: WhiteCircle, api: MockAPI) -> None:
    api.reply(httpx2.Response(302, headers={"location": "https://elsewhere.example.com/"}))
    with pytest.raises(APIStatusError) as caught:
        client.request("POST", "/api/event", body={})
    assert caught.value.status_code == 302
    assert len(api.requests) == 1


@pytest.mark.parametrize(
    ("method", "status", "attempts"),
    [
        ("POST", 429, 3),
        ("POST", 503, 3),
        ("POST", 502, 1),
        ("POST", 504, 1),
        ("POST", 500, 1),
        ("POST", 408, 1),
        ("POST", 402, 1),
        ("GET", 429, 3),
        ("GET", 503, 3),
        ("GET", 502, 3),
        ("GET", 504, 3),
        ("GET", 500, 1),
        ("GET", 408, 1),
    ],
)
def test_retry_policy_by_status_and_method(
    client: WhiteCircle, api: MockAPI, method: str, status: int, attempts: int
) -> None:
    api.reply(*[httpx2.Response(status, json={"error": "nope"}) for _ in range(3)])
    with pytest.raises(APIStatusError):
        client.request(method, "/api/event", body={} if method == "POST" else None)
    assert len(api.requests) == attempts


def test_retry_then_success(client: WhiteCircle, api: MockAPI, sleeps: list[float]) -> None:
    api.json(503, {"error": "busy"})
    api.json(200, {"ok": True})
    assert client.request("POST", "/api/event", body={}) == {"ok": True}
    assert len(api.requests) == 2
    assert 0.375 <= sleeps[0] <= 0.5


def test_backoff_is_exponential_with_jitter_and_capped(api: MockAPI, sleeps: list[float]) -> None:
    client = make_client(api, max_retries=6)
    api.reply(*[httpx2.Response(503) for _ in range(7)])
    with pytest.raises(InternalServerError):
        client.request("GET", "/api/usage")
    for attempt, delay in enumerate(sleeps):
        expected = min(0.5 * 2**attempt, 8.0)
        assert expected * 0.75 <= delay <= expected
    assert len(sleeps) == 6


def test_rate_limit_waits_at_least_one_second(client: WhiteCircle, api: MockAPI, sleeps: list[float]) -> None:
    api.json(429, {"error": "Rate limit exceeded. Please reduce request frequency."})
    api.json(200, {})
    client.request("POST", "/api/event", body={})
    assert sleeps == [1.0]


def _assert_replayed(
    requests: list[httpx2.Request], count: int, method: str, path: str, body: dict[str, object] | None = None
) -> None:
    assert len(requests) == count
    for request in requests:
        assert (request.method, request.url.path) == (method, path)
        if body is None:
            assert request.content == b""
        else:
            assert json.loads(request.content) == body


@pytest.mark.parametrize(("header", "expected"), [("0", 1.0), ("0.2", 1.0), ("1", 1.0), ("3.5", 3.5), ("30", 8.0)])
def test_rate_limit_honors_and_clamps_retry_after(
    client: WhiteCircle, api: MockAPI, sleeps: list[float], header: str, expected: float
) -> None:
    api.json(429, {"error": "Rate limit exceeded"}, headers={"Retry-After": header})
    api.json(200, {})
    client.request("POST", "/api/event", body={"n": 1})
    assert sleeps == [expected]
    _assert_replayed(api.requests, 2, "POST", "/api/event", {"n": 1})


@pytest.mark.parametrize("header", ["Wed, 21 Oct 2026 07:28:00 GMT", "soon", "-2", "nan", "inf"])
def test_non_numeric_retry_after_falls_back_to_backoff(api: MockAPI, sleeps: list[float], header: str) -> None:
    client = make_client(api, max_retries=3)
    for _ in range(3):
        api.json(429, {"error": "Rate limit exceeded"}, headers={"Retry-After": header})
    api.json(200, {})
    client.request("POST", "/api/event", body={"n": 2})
    assert sleeps[0] == 1.0
    assert sleeps[1] == 1.0
    assert 1.5 <= sleeps[2] <= 2.0
    _assert_replayed(api.requests, 4, "POST", "/api/event", {"n": 2})


async def test_async_rate_limit_honors_retry_after(
    async_client: AsyncWhiteCircle, api: MockAPI, sleeps: list[float]
) -> None:
    api.json(429, {"error": "Rate limit exceeded"}, headers={"retry-after": "2.5"})
    api.json(200, {"ok": True})
    assert await async_client.request("POST", "/api/events", body={"events": []}) == {"ok": True}
    assert sleeps == [2.5]
    _assert_replayed(api.requests, 2, "POST", "/api/events", {"events": []})


def test_monthly_quota_429_is_not_retried(client: WhiteCircle, api: MockAPI, sleeps: list[float]) -> None:
    api.json(
        429,
        {"error": "Monthly request quota exceeded for promotional plan."},
        headers={"Retry-After": "1"},
    )
    with pytest.raises(RateLimitError, match="quota"):
        client.request("POST", "/api/event", body={"n": 3})
    _assert_replayed(api.requests, 1, "POST", "/api/event", {"n": 3})
    assert sleeps == []


def test_retry_after_is_ignored_on_503(client: WhiteCircle, api: MockAPI, sleeps: list[float]) -> None:
    api.json(503, {"error": "busy"}, headers={"Retry-After": "5"})
    api.json(200, {})
    client.request("POST", "/api/event", body={"n": 4})
    assert len(sleeps) == 1
    assert 0.375 <= sleeps[0] <= 0.5
    _assert_replayed(api.requests, 2, "POST", "/api/event", {"n": 4})


@pytest.mark.parametrize("error", [httpx2.ReadTimeout("slow"), httpx2.ReadError("reset"), httpx2.WriteError("x")])
def test_billable_post_is_never_resent_once_it_may_have_arrived(
    client: WhiteCircle, api: MockAPI, error: httpx2.TransportError
) -> None:
    api.reply(error, httpx2.Response(200, json={}))
    with pytest.raises(APIConnectionError):
        client.request("POST", "/api/event", body={"event": {"type": "message"}})
    assert len(api.requests) == 1


@pytest.mark.parametrize("error", [httpx2.ConnectError("refused"), httpx2.ConnectTimeout("t"), httpx2.PoolTimeout("t")])
def test_never_sent_errors_are_retried_for_every_method(
    client: WhiteCircle, api: MockAPI, error: httpx2.TransportError
) -> None:
    api.reply(error, httpx2.Response(200, json={"ok": True}))
    assert client.request("POST", "/api/event", body={}) == {"ok": True}
    assert len(api.requests) == 2


def test_get_is_retried_after_a_read_timeout(client: WhiteCircle, api: MockAPI) -> None:
    api.reply(httpx2.ReadTimeout("slow"), httpx2.Response(200, json={}))
    client.request("GET", "/api/usage")
    assert len(api.requests) == 2


def test_connection_errors_after_retries(client: WhiteCircle, api: MockAPI) -> None:
    api.reply(*[httpx2.ConnectError("refused") for _ in range(3)])
    with pytest.raises(APIConnectionError) as caught:
        client.request("GET", "/api/usage")
    assert not isinstance(caught.value, APITimeoutError)
    assert len(api.requests) == 3

    api.reply(*[httpx2.ConnectTimeout("t") for _ in range(3)])
    with pytest.raises(APITimeoutError):
        client.request("GET", "/api/usage")


def test_max_retries_zero(api: MockAPI) -> None:
    client = make_client(api, max_retries=0)
    api.json(503, {})
    with pytest.raises(InternalServerError):
        client.request("GET", "/api/usage")
    assert len(api.requests) == 1


@pytest.mark.parametrize(
    ("status", "error_class"),
    [
        (400, BadRequestError),
        (401, AuthenticationError),
        (402, PaymentRequiredError),
        (403, PermissionDeniedError),
        (404, NotFoundError),
        (409, ConflictError),
        (422, UnprocessableEntityError),
        (429, RateLimitError),
        (500, InternalServerError),
        (502, InternalServerError),
        (418, APIStatusError),
    ],
)
def test_status_maps_to_error_class(api: MockAPI, status: int, error_class: type[APIStatusError]) -> None:
    client = make_client(api, max_retries=0)
    api.json(status, {"error": "Invalid API key"})
    with pytest.raises(error_class) as caught:
        client.request("GET", "/api/usage")
    assert type(caught.value) is error_class
    assert caught.value.status_code == status
    assert caught.value.message == "Invalid API key"
    assert caught.value.body == {"error": "Invalid API key"}
    assert str(caught.value) == f"{status}: Invalid API key"


def test_text_plain_error_body(client: WhiteCircle, api: MockAPI) -> None:
    api.reply(httpx2.Response(400, text="Unsupported API version", headers={"content-type": "text/plain"}))
    with pytest.raises(BadRequestError) as caught:
        client.request("POST", "/api/event", body={})
    assert caught.value.message == "Unsupported API version"
    assert caught.value.body == "Unsupported API version"


def test_error_body_fallbacks(api: MockAPI) -> None:
    client = make_client(api, max_retries=0)
    api.reply(httpx2.Response(404))
    with pytest.raises(NotFoundError, match="Not Found"):
        client.request("GET", "/api/missing")
    api.json(400, {"detail": "other shape"})
    with pytest.raises(BadRequestError) as caught:
        client.request("GET", "/api/x")
    assert caught.value.message == "Bad Request"
    assert caught.value.body == {"detail": "other shape"}


def test_errors_never_carry_the_api_key(client: WhiteCircle, api: MockAPI) -> None:
    api.json(401, {"error": "Invalid API key"})
    with pytest.raises(AuthenticationError) as caught:
        client.request("GET", "/api/usage")
    error = caught.value
    assert "authorization" not in error.request.headers
    assert "authorization" not in error.response.request.headers
    assert error.request.headers["whitecircle-version"] == "2026-06-01"
    assert "authorization" in api.last.headers  # the real request still had it
    assert API_KEY not in repr(error) and API_KEY not in str(error)

    api.reply(httpx2.ConnectError("refused"), httpx2.ConnectError("refused"), httpx2.ConnectError("refused"))
    with pytest.raises(APIConnectionError) as connection_error:
        client.request("GET", "/api/usage")
    assert "authorization" not in connection_error.value.request.headers


def test_errors_pickle(client: WhiteCircle, api: MockAPI) -> None:
    api.json(404, {"error": "Not here"})
    with pytest.raises(NotFoundError) as caught:
        client.request("GET", "/api/x")
    restored = pickle.loads(pickle.dumps(caught.value))
    assert type(restored) is NotFoundError
    assert (restored.status_code, restored.message, str(restored)) == (404, "Not here", "404: Not here")


def test_with_options_shares_the_pool_and_overrides(client: WhiteCircle, api: MockAPI) -> None:
    fast = client.with_options(timeout=5, max_retries=0, environment_id="env_other", default_headers={"X-A": "1"})
    assert fast._client is client._client
    assert (fast.timeout, fast.max_retries, fast.environment_id) == (5, 0, "env_other")
    assert (client.max_retries, client.environment_id) == (2, "env_test")
    assert fast.base_url == client.base_url and fast.api_key == client.api_key
    assert fast.events is not client.events

    api.json(503, {})
    with pytest.raises(InternalServerError):
        fast.request("GET", "/api/usage")
    assert len(api.requests) == 1
    assert api.last.headers["x-a"] == "1"
    assert api.last.extensions["timeout"] == {"connect": 5, "read": 5, "write": 5, "pool": 5}

    assert client.copy(environment_id=None).environment_id is None


def test_closing_a_copy_keeps_the_shared_pool_open() -> None:
    client = WhiteCircle(api_key=API_KEY)
    client.copy().close()
    assert not client._client.is_closed
    with client:
        pass
    assert client._client.is_closed


def test_default_timeout(client: WhiteCircle, api: MockAPI) -> None:
    api.json(body={})
    client.request("GET", "/api/usage")
    assert api.last.extensions["timeout"] == {"connect": 5.0, "read": 60.0, "write": 60.0, "pool": 60.0}
    api.json(body={})
    client.request("GET", "/api/usage", timeout=None)
    assert api.last.extensions["timeout"] == {"connect": None, "read": None, "write": None, "pool": None}


async def test_async_request_retry_and_errors(
    async_client: AsyncWhiteCircle, api: MockAPI, sleeps: list[float]
) -> None:
    api.json(503, {"error": "busy"})
    api.json(200, {"ok": True})
    assert await async_client.request("POST", "/api/event", body={"a": 1}) == {"ok": True}
    _assert_replayed(api.requests, 2, "POST", "/api/event", {"a": 1})
    assert api.last.headers["whitecircle-version"] == "2026-06-01"

    api.reply(httpx2.ReadTimeout("slow"))
    with pytest.raises(APITimeoutError):
        await async_client.request("POST", "/api/event", body={"k": "timeout"})

    api.json(429, {"error": "Monthly request quota exceeded for promotional plan."})
    with pytest.raises(RateLimitError):
        await async_client.request("POST", "/api/event", body={"k": "quota"})
    assert len(api.requests) == 4

    # GET retries 502 and 504; 429 waits at least 1s; ConnectError retries on POST.
    start = len(api.requests)
    api.json(502, {})
    api.json(504, {})
    api.json(200, {"ok": "get"})
    assert await async_client.request("GET", "/api/usage") == {"ok": "get"}
    _assert_replayed(api.requests[start:], 3, "GET", "/api/usage")

    start = len(api.requests)
    before_429 = len(sleeps)
    api.json(429, {"error": "Too many requests"})
    api.json(200, {"ok": "429"})
    assert await async_client.request("POST", "/api/event", body={"k": "429"}) == {"ok": "429"}
    assert sleeps[before_429] >= 1.0
    _assert_replayed(api.requests[start:], 2, "POST", "/api/event", {"k": "429"})

    start = len(api.requests)
    api.reply(httpx2.ConnectError("refused"))
    api.json(200, {"ok": "conn"})
    assert await async_client.request("POST", "/api/event", body={"k": "conn"}) == {"ok": "conn"}
    _assert_replayed(api.requests[start:], 2, "POST", "/api/event", {"k": "conn"})


def test_path_param_rejects_empty_and_escapes_slashes() -> None:
    with pytest.raises(ValueError):
        path_param("")
    assert path_param("a/b c") == "a%2Fb%20c"


async def test_async_copy_and_close() -> None:
    client = AsyncWhiteCircle(api_key=API_KEY)
    copy = client.with_options(max_retries=0)
    assert copy._client is client._client
    await copy.close()
    assert not client._client.is_closed
    async with client:
        pass
    assert client._client.is_closed


def test_prepare_body() -> None:
    class Item(BaseModel):
        name: str
        arguments: dict[str, object] | None = None
        note: str | None = None

    prepared = prepare_body(
        {
            "skip": None,
            "gone": omit,
            "cleared": null,
            "item": Item(name="a", arguments=None),
            "items": (Item(name="b"),),
            "metadata": {"user": None, "drop": omit, "tags": {"x"}},
            "at": datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
        }
    )
    assert prepared == {
        "cleared": None,
        "item": {"name": "a", "arguments": None},
        "items": [{"name": "b"}],
        "metadata": {"user": None, "tags": ["x"]},
        "at": "2026-06-01T12:00:00+00:00",
    }
    with pytest.raises(ValueError, match="timezone"):
        prepare_body({"at": datetime(2026, 6, 1)})


def test_prepare_body_applies_its_rules_inside_models() -> None:
    class Color(enum.Enum):
        RED = "red"

    class Inner(BaseModel):
        at: datetime | None = None
        data: Any = None

    class Outer(BaseModel):
        inner: Inner
        id: uuid.UUID | None = None
        color: Color | None = None

    aware = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    item = Outer(inner=Inner(at=aware, data={"keep": None, "drop": omit}), id=uuid.UUID(int=1), color=Color.RED)
    assert prepare_body({"item": item}) == {
        "item": {
            "inner": {"at": "2026-06-01T12:00:00+00:00", "data": {"keep": None}},
            "id": "00000000-0000-0000-0000-000000000001",
            "color": "red",
        }
    }
    with pytest.raises(ValueError, match="timezone"):
        prepare_body({"item": Outer(inner=Inner(at=datetime(2026, 6, 1)))})


def test_logging_level_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    previous = logger.level
    root_handlers = list(logging.getLogger().handlers)
    try:
        monkeypatch.setenv("WHITECIRCLE_LOG", "debug")
        setup_logging()
        assert logger.level == logging.DEBUG
        assert sum(isinstance(f, SensitiveHeadersFilter) for f in logger.filters) == 1
        assert logging.getLogger().handlers == root_handlers  # never basicConfig
    finally:
        logger.setLevel(previous)


def test_sensitive_headers_filter() -> None:
    record = logging.LogRecord("whitecircle", logging.DEBUG, __file__, 1, "%(headers)s", None, None)
    record.args = {"headers": {"Authorization": f"Bearer {API_KEY}", "Accept": "application/json"}}
    SensitiveHeadersFilter().filter(record)
    assert API_KEY not in record.getMessage()
    assert "application/json" in record.getMessage()


def test_logs_never_include_keys_or_query_strings(
    client: WhiteCircle, api: MockAPI, caplog: pytest.LogCaptureFixture
) -> None:
    api.json(503, {})
    api.json(200, {})
    with caplog.at_level(logging.DEBUG, logger="whitecircle"):
        client.request("GET", "/api/user/risk", params={"email": "person@example.com"})
    assert "GET /api/user/risk -> 503" in caplog.text
    assert "Retrying GET /api/user/risk" in caplog.text
    assert API_KEY not in caplog.text and "person@example.com" not in caplog.text


def test_default_headers_merge_case_insensitively(api: MockAPI) -> None:
    client = make_client(api, default_headers={"authorization": "Bearer other", "x-team": "a", "ACCEPT": omit})
    api.json(body={})
    client.request("GET", "/api/usage")
    assert api.last.headers.get_list("authorization") == ["Bearer other"]
    assert api.last.headers["accept"] == "*/*"

    copy = client.copy(default_headers={"X-Team": "b", "X-Other": "c"})
    api.json(body={})
    copy.request("GET", "/api/usage")
    assert api.last.headers.get_list("x-team") == ["b"]
    assert api.last.headers["x-other"] == "c"
    assert api.last.headers["accept"] == "*/*"


def test_json_content_type_is_matched_case_insensitively(client: WhiteCircle, api: MockAPI) -> None:
    api.reply(httpx2.Response(200, content=b'{"ok": true}', headers={"Content-Type": "Application/JSON"}))
    assert client.request("GET", "/api/usage") == {"ok": True}
    api.reply(httpx2.Response(400, content=b'{"error": "bad"}', headers={"Content-Type": "APPLICATION/JSON"}))
    with pytest.raises(BadRequestError, match="bad"):
        client.request("GET", "/api/usage")


def test_redirect_next_request_and_history_are_redacted(api: MockAPI) -> None:
    client = make_client(api)
    api.reply(httpx2.Response(302, headers={"location": "https://eu.whitecircle.com/api/elsewhere"}))
    with pytest.raises(APIStatusError) as caught:
        client.request("GET", "/api/usage")
    next_request = caught.value.response.next_request
    assert next_request is not None and "authorization" not in next_request.headers

    transport = httpx2.MockTransport(api.handler)
    following = WhiteCircle(api_key=API_KEY, http_client=httpx2.Client(transport=transport, follow_redirects=True))
    api.reply(
        httpx2.Response(302, headers={"location": "https://eu.whitecircle.com/api/elsewhere"}),
        httpx2.Response(404, json={"error": "gone"}),
    )
    with pytest.raises(NotFoundError) as followed:
        following.request("GET", "/api/usage")
    hop = followed.value.response.history[0]
    assert "authorization" in api.requests[-2].headers
    assert "authorization" not in hop.request.headers
    assert hop.next_request is None or "authorization" not in hop.next_request.headers


def test_injected_http_client_timeout_is_inherited(api: MockAPI) -> None:
    transport = httpx2.MockTransport(api.handler)
    client = WhiteCircle(api_key=API_KEY, http_client=httpx2.Client(transport=transport, timeout=12.0))
    api.json(body={})
    client.request("GET", "/api/usage")
    assert api.last.extensions["timeout"] == {"connect": 12.0, "read": 12.0, "write": 12.0, "pool": 12.0}

    explicit = WhiteCircle(api_key=API_KEY, timeout=3, http_client=httpx2.Client(transport=transport, timeout=12.0))
    api.json(body={})
    explicit.request("GET", "/api/usage")
    assert api.last.extensions["timeout"]["read"] == 3


def test_path_without_leading_slash(client: WhiteCircle, api: MockAPI) -> None:
    api.json(body={})
    client.request("GET", "api/usage")
    assert str(api.last.url) == "https://eu.whitecircle.com/api/usage"


def test_backoff_exponent_is_capped(client: WhiteCircle) -> None:
    assert client._retry_delay(5000) <= 8.0


def test_bool_max_retries_is_rejected() -> None:
    with pytest.raises(ValueError, match="max_retries"):
        WhiteCircle(api_key=API_KEY, max_retries=True)


def test_copy_can_change_region_and_reports_closed() -> None:
    client = WhiteCircle(api_key="wceu-k")
    us = client.copy(region="us")
    assert (us.region, str(us.base_url)) == ("us", "https://us.whitecircle.com")
    assert client.copy().region == "eu"
    assert not client.is_closed()
    client.close()
    assert client.is_closed() and us.is_closed()


async def test_async_copy_region_and_is_closed() -> None:
    client = AsyncWhiteCircle(api_key="wceu-k")
    assert client.with_options(region="us").region == "us"
    assert not client.is_closed()
    await client.close()
    assert client.is_closed()
