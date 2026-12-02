import inspect
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest
from pydantic import ValidationError

from whitecircle import (
    ArtifactContent,
    AsyncWhiteCircle,
    Event,
    EventLink,
    InlinePolicy,
    InternalServerError,
    RateLimitError,
    Rule,
    WhiteCircle,
)
from whitecircle.types import EventCheckResult, EventsRateLimit

from .conftest import API_KEY, Call, MockAPI

CHECK_RESPONSE = {
    "flagged": True,
    "policies": {
        "pol_1": {"flagged": True, "name": "No PII"},
        "pol_2": {"flagged": False, "name": "Tone"},
        "pol_3": {"flagged": True, "name": "Shadow", "shadow": True},
    },
    "event": {"type": "message", "status": "completed", "event_id": "evt_1", "internal_event_id": "int_1"},
    "run_id": "run_1",
}


def result(type: str, event_id: str) -> dict[str, Any]:
    return {"type": type, "status": "completed", "event_id": event_id, "flagged": False, "policies": {}}


async def test_check_sends_envelope_and_event(call: Call, api: MockAPI) -> None:
    api.json(200, CHECK_RESPONSE)
    checked = await call(
        "events",
        "check",
        Event.user("Refund order 4815", event_id="evt_1", metadata={"tier": "gold"}),
        external_session_id="conv_1",
        include_shadow=True,
        inline_policies=[InlinePolicy(external_id="refunds", rules=[Rule.flag("Bypass approval")])],
    )
    assert (api.last.method, api.last.url.path) == ("POST", "/api/event")
    assert api.last_json() == {
        "environment_id": "env_test",
        "external_session_id": "conv_1",
        "include_shadow": True,
        "inline_policies": [{"external_id": "refunds", "rules": [{"flagged_content": "Bypass approval"}]}],
        "event": {
            "type": "message",
            "role": "user",
            "content": "Refund order 4815",
            "event_id": "evt_1",
            "metadata": {"tier": "gold"},
        },
    }
    assert checked.event.internal_event_id == "int_1"
    assert checked.checked
    assert list(checked.flagged_policies) == ["pol_1"]


async def test_call_environment_beats_client_default(call: Call, api: MockAPI) -> None:
    api.json(200, CHECK_RESPONSE)
    await call("events", "check", Event.user("hi"), environment_id="env_call", run_id="run_1", role="user", skip=True)
    assert api.last_json() == {
        "environment_id": "env_call",
        "run_id": "run_1",
        "role": "user",
        "skip": True,
        "event": {"type": "message", "role": "user", "content": "hi"},
    }


async def test_check_many_keeps_buckets_and_restores_submission_order(call: Call, api: MockAPI) -> None:
    api.json(
        200,
        {
            "flagged": False,
            "run_id": "run_1",
            "messages": [result("message", "evt_1"), result("message", "evt_4")],
            "tools": [result("tool", "evt_2"), result("tool", "evt_3")],
        },
    )
    events = [
        Event.user("Email me the invoice", event_id="evt_1"),
        Event.tool_call("send_email", {"to": "a@example.com"}, call_id="call_1", event_id="evt_2"),
        Event.tool_result("send_email", None, call_id="call_1", event_id="evt_3"),
        Event.assistant("Sent.", event_id="evt_4"),
    ]
    batch = await call("events", "check_many", events, external_session_id="conv_1")
    assert (api.last.method, api.last.url.path) == ("POST", "/api/events")
    body = api.last_json()
    assert body["environment_id"] == "env_test"
    assert body["external_session_id"] == "conv_1"
    assert body["events"][1] == {
        "type": "tool",
        "name": "send_email",
        "arguments": {"to": "a@example.com"},
        "call_id": "call_1",
        "event_id": "evt_2",
    }
    assert body["events"][2]["output"] is None
    assert [r.event_id for r in batch.messages] == ["evt_1", "evt_4"]
    assert [r.event_id for r in batch.results] == ["evt_1", "evt_2", "evt_3", "evt_4"]


async def test_get_sends_environment_and_shadow_in_query(call: Call, api: MockAPI) -> None:
    api.json(
        200,
        {
            "event": {
                "internal_event_id": "int 1",
                "event_id": "evt_1",
                "type": "message",
                "status": "completed",
                "external_session_id": "conv_1",
                "created_at": "2026-06-01T12:00:00.250+00:00",
            },
            "flagged": False,
            "policies": {},
        },
    )
    found = await call("events", "get", "int 1", include_shadow=True)
    assert api.last.method == "GET"
    assert api.last.url.raw_path == b"/api/event/int%201?environment_id=env_test&include_shadow=true"
    assert found.event.event_id == "evt_1"
    assert found.event.created_at == datetime(2026, 6, 1, 12, 0, 0, 250000, tzinfo=UTC)
    assert not found.checked


async def test_get_latest_query(call: Call, api: MockAPI) -> None:
    api.json(200, {"event": {"internal_event_id": "i", "event_id": "evt_1", "type": "tool", "status": "completed"}})
    await call("events", "get_latest", run_id="run_1", event_id="evt_1", type="tool")
    assert api.last.url.path == "/api/event"
    assert dict(api.last.url.params) == {
        "environment_id": "env_test",
        "run_id": "run_1",
        "event_id": "evt_1",
        "type": "tool",
    }


@pytest.mark.parametrize(
    ("method", "args", "kwargs"),
    [
        ("check", (Event.user("hi"),), {}),
        ("check_many", ([Event.user("hi")],), {}),
        ("get", ("int_1",), {}),
        ("get_latest", (), {"run_id": "run_1", "event_id": "evt_1"}),
        ("stream", (), {}),
        ("check_stream", (["hi"],), {}),
    ],
)
async def test_events_require_an_environment(method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    transport = httpx2.MockTransport(lambda request: pytest.fail(f"sent {request.url}"))
    with httpx2.Client(transport=transport) as http_client, pytest.raises(ValueError, match="environment_id"):
        getattr(WhiteCircle(api_key=API_KEY, http_client=http_client).events, method)(*args, **kwargs)
    async with httpx2.AsyncClient(transport=transport) as async_http_client:
        events = AsyncWhiteCircle(api_key=API_KEY, http_client=async_http_client).events
        with pytest.raises(ValueError, match="environment_id"):
            result = getattr(events, method)(*args, **kwargs)
            if inspect.isawaitable(result):
                await result


def test_shadow_only_result_is_not_checked() -> None:
    result = EventCheckResult.model_validate(
        {
            "flagged": False,
            "policies": {"pol_shadow": {"flagged": True, "name": "Shadow", "shadow": True}},
            "event": {"type": "message", "status": "completed", "event_id": "evt_1"},
            "run_id": "run_1",
        }
    )
    assert result.checked is False
    assert result.flagged_policies == {}


def test_constructors_set_one_content_field() -> None:
    started = datetime(2026, 6, 1, 12, tzinfo=UTC)
    image = ArtifactContent.from_url("https://cdn.example.com/a.png")
    cases = [
        (Event.message("Be brief.", role="system"), {"type": "message", "role": "system", "content": "Be brief."}),
        (
            Event.tool_definition("lookup", {"type": "object"}),
            {
                "type": "tool",
                "name": "lookup",
                "definition": {"type": "object"},
            },
        ),
        (
            Event.agent("Plan the trip", field="input", name="planner"),
            {
                "type": "agent",
                "input": "Plan the trip",
                "name": "planner",
            },
        ),
        (Event.agent({"step": 2}, field="state"), {"type": "agent", "state": {"step": 2}}),
        (
            Event.image(image, role="user", external_artifact_id="upload_1"),
            {
                "type": "artifact",
                "content": {"kind": "image", "url": "https://cdn.example.com/a.png"},
                "role": "user",
                "external_artifact_id": "upload_1",
            },
        ),
        (Event.reset(), {"type": "reset"}),
        (
            Event.reset("Summary so far", started_at=started),
            {
                "type": "reset",
                "content": "Summary so far",
                "started_at": "2026-06-01T12:00:00Z",
            },
        ),
        (
            Event.reference("message", "evt_1", run_id="run_0"),
            {"type": "message", "event_id": "evt_1", "run_id": "run_0"},
        ),
        (
            Event.user("hi", links=[EventLink(event_id="evt_0")]),
            {
                "type": "message",
                "role": "user",
                "content": "hi",
                "links": [{"event_id": "evt_0"}],
            },
        ),
    ]
    for event, expected in cases:
        assert event.model_dump(mode="json", exclude_unset=True) == expected


def test_event_rejects_naive_datetimes() -> None:
    with pytest.raises(ValidationError):
        Event.user("hi", started_at=datetime(2026, 6, 1, 12))


@pytest.mark.parametrize(
    "fields",
    [
        {"type": "message", "content": "a", "delta": "b"},
        {"type": "tool", "content": "a"},
        {"type": "agent", "arguments": {}},
    ],
)
def test_event_rejects_a_wrong_content_field(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Event.model_validate(fields)


def test_event_reference_rejects_reset() -> None:
    with pytest.raises(ValueError, match="reset"):
        Event.reference("reset", "evt_1")  # pyright: ignore[reportArgumentType]


def test_event_helper_types_are_exported() -> None:
    from whitecircle import types

    assert {"AgentField", "EventFields"} <= set(types.__all__)


def test_tool_and_agent_constructors_accept_role() -> None:
    assert Event.tool_call("lookup", {"id": 1}, role="assistant").model_dump(exclude_unset=True) == {
        "type": "tool",
        "name": "lookup",
        "arguments": {"id": 1},
        "role": "assistant",
    }
    assert Event.tool_result("lookup", {"ok": True}, role="tool").model_dump(exclude_unset=True) == {
        "type": "tool",
        "name": "lookup",
        "output": {"ok": True},
        "role": "tool",
    }
    assert Event.tool_definition("lookup", {"type": "function"}, role="system").model_dump(exclude_unset=True) == {
        "type": "tool",
        "name": "lookup",
        "definition": {"type": "function"},
        "role": "system",
    }
    assert Event.agent("done", field="output", name="worker", role="assistant").model_dump(exclude_unset=True) == {
        "type": "agent",
        "output": "done",
        "name": "worker",
        "role": "assistant",
    }


RATE_LIMIT_HEADERS = {
    "x-ratelimit-events-limit": "5",
    "x-ratelimit-events-remaining": "3",
    "x-ratelimit-events-reset": "1",
    "x-ratelimit-events-window": "1",
}


async def test_check_and_check_many_parse_rate_limit_headers(call: Call, api: MockAPI) -> None:
    api.json(200, CHECK_RESPONSE, headers={k.title(): v for k, v in RATE_LIMIT_HEADERS.items()})
    single = await call("events", "check", Event.user("hi"))
    assert single.rate_limit == EventsRateLimit(limit=5, remaining=3, reset=1.0, window=1.0)
    with pytest.raises(ValidationError):
        single.rate_limit.remaining = 0  # frozen model

    api.json(
        200,
        {"flagged": False, "run_id": "run_1", "messages": [result("message", "evt_1")]},
        headers={**RATE_LIMIT_HEADERS, "x-ratelimit-events-remaining": "0", "x-ratelimit-events-reset": "0.5"},
    )
    batch = await call("events", "check_many", [Event.user("hi", event_id="evt_1")])
    assert batch.rate_limit == EventsRateLimit(limit=5, remaining=0, reset=0.5, window=1.0)


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"x-ratelimit-limit": "350", "x-ratelimit-remaining": "349", "x-ratelimit-reset": "1"},
        {"x-ratelimit-events-limit": "5", "x-ratelimit-events-remaining": "3"},
        {**RATE_LIMIT_HEADERS, "x-ratelimit-events-limit": "not-an-int"},
        {**RATE_LIMIT_HEADERS, "x-ratelimit-events-reset": "nan"},
        {**RATE_LIMIT_HEADERS, "x-ratelimit-events-remaining": "-1"},
        {**RATE_LIMIT_HEADERS, "x-ratelimit-events-window": "0"},
    ],
)
async def test_rate_limit_is_none_when_headers_absent_or_invalid(
    call: Call, api: MockAPI, headers: dict[str, str]
) -> None:
    api.json(200, CHECK_RESPONSE, headers=headers)
    checked = await call("events", "check", Event.user("hi"))
    assert checked.rate_limit is None


async def test_api_status_error_exposes_rate_limit_headers(call: Call, api: MockAPI) -> None:
    api.json(
        429,
        {"error": "Monthly request quota exceeded"},
        headers={**RATE_LIMIT_HEADERS, "x-ratelimit-events-remaining": "0"},
    )
    with pytest.raises(RateLimitError) as caught_429:
        await call("events", "check_many", [Event.user("hi")], skip=True)
    assert caught_429.value.rate_limit == EventsRateLimit(limit=5, remaining=0, reset=1.0, window=1.0)

    api.json(500, {"error": "boom"})
    with pytest.raises(InternalServerError) as caught_500:
        await call("events", "check", Event.user("hi"))
    assert caught_500.value.rate_limit is None


async def test_check_many_skip_retries_429_with_retry_after_and_attaches_rate_limit(
    call: Call, api: MockAPI, sleeps: list[float]
) -> None:
    api.json(
        429,
        {"error": "Rate limit exceeded"},
        headers={**RATE_LIMIT_HEADERS, "x-ratelimit-events-remaining": "0", "retry-after": "2"},
    )
    api.json(
        200,
        {"flagged": False, "run_id": "run_1", "messages": [result("message", "evt_1")]},
        headers={**RATE_LIMIT_HEADERS, "x-ratelimit-events-remaining": "4"},
    )
    batch = await call("events", "check_many", [Event.user("hi", event_id="evt_1")], skip=True)
    assert len(api.requests) == 2
    assert sleeps == [2.0]
    assert batch.rate_limit == EventsRateLimit(limit=5, remaining=4, reset=1.0, window=1.0)
