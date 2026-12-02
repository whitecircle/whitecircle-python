from typing import Any

import pytest

from whitecircle.types import Appeal, StrikeCreateResult, UserProperties, UserRisk

from .conftest import Call, MockAPI

SESSION_ID = "5f8a31d6-4b2f-4e61-88d5-cc537e4af79e"
STRIKE = {
    "points": 15,
    "created_at": "2026-06-01T12:00:00Z",
    "expires_at": None,
    "reason": "manual",
    "internal_session_id": SESSION_ID,
    "external_session_id": "session-456",
    "appeal": None,
    "policy": {"id": "pol_1", "name": "Adult Content", "severity": "high"},
}


async def test_risk(call: Call, api: MockAPI) -> None:
    api.json(200, {"total_strike_points": 15, "strikes": [STRIKE], "action": "Suspend", "action_expires_at": None})
    risk = await call("users", "risk", user_id="user-123")
    assert (api.last.method, api.last.url.path, dict(api.last.url.params)) == (
        "GET",
        "/api/user/risk",
        {"id": "user-123"},
    )
    assert isinstance(risk, UserRisk)
    assert (risk.action, risk.strikes[0].policy.severity, risk.strikes[0].expires_at) == ("Suspend", "high", None)


async def test_create_strike(call: Call, api: MockAPI) -> None:
    api.json(200, {"strike": STRIKE, "action": None, "action_expires_at": None})
    result = await call(
        "users.strikes",
        "create",
        policy_id="pol_1",
        severity_level_id="sev_1",
        email="user@example.com",
        external_session_id="session-456",
    )
    assert (api.last.method, api.last.url.path) == ("POST", "/api/user/strike")
    assert api.last_json() == {
        "policy_id": "pol_1",
        "severity_level_id": "sev_1",
        "email": "user@example.com",
        "external_session_id": "session-456",
    }
    assert isinstance(result, StrikeCreateResult)
    assert result.strike.reason == "manual"


async def test_appeals(call: Call, api: MockAPI) -> None:
    api.json(200, {"appeal_id": "app_1", "status": "created"})
    api.json(
        200,
        {
            "appeal_id": "app_1",
            "status": "in_review",
            "current_level": "high",
            "current_points": 15,
            "updated_by": None,
        },
    )
    created = await call("users.appeals", "create", reason="Mistake", session_id=SESSION_ID)
    assert (api.last.method, api.last.url.path) == ("POST", "/api/user/strike/appeal")
    assert api.last_json() == {"reason": "Mistake", "session_id": SESSION_ID}
    assert created.status == "created"
    appeal = await call("users.appeals", "get", appeal_id="app_1")
    assert (api.last.method, dict(api.last.url.params)) == ("GET", {"appeal_id": "app_1"})
    assert isinstance(appeal, Appeal)
    assert appeal.current_level == "high"


def test_user_risk_defaults_when_optional_fields_omitted() -> None:
    risk = UserRisk.model_validate({})
    assert (risk.total_strike_points, risk.strikes, risk.action, risk.action_expires_at) == (0, [], None, None)


async def test_responses_parse_when_the_server_omits_nulls(call: Call, api: MockAPI) -> None:
    strike = {key: value for key, value in STRIKE.items() if value is not None}
    del strike["external_session_id"]
    api.json(200, {"total_strike_points": 15, "strikes": [strike]})
    api.json(200, {"strike": strike})
    api.json(200, {"appeal_id": "app_1", "status": "closed", "current_points": 0})
    risk = await call("users", "risk", email="user@example.com")
    assert (risk.action, risk.action_expires_at) == (None, None)
    assert (risk.strikes[0].expires_at, risk.strikes[0].external_session_id, risk.strikes[0].appeal) == (
        None,
        None,
        None,
    )
    created = await call(
        "users.strikes", "create", policy_id="p", severity_level_id="s", user_id="u", internal_session_id="i"
    )
    assert (created.action, created.action_expires_at) == (None, None)
    appeal = await call("users.appeals", "get", strike_id="s")
    assert (appeal.current_level, appeal.updated_by) == (None, None)


@pytest.mark.parametrize(
    ("resource", "method", "kwargs"),
    [
        ("users", "risk", {}),
        ("users", "risk", {"email": "a@b.c", "user_id": "u"}),
        ("users.strikes", "create", {"policy_id": "p", "severity_level_id": "s", "internal_session_id": "i"}),
        ("users.strikes", "create", {"policy_id": "p", "severity_level_id": "s", "user_id": "u"}),
        (
            "users.strikes",
            "create",
            {
                "policy_id": "p",
                "severity_level_id": "s",
                "user_id": "u",
                "internal_session_id": "i",
                "external_session_id": "e",
            },
        ),
        ("users.appeals", "create", {"reason": "r"}),
        ("users.appeals", "create", {"reason": "r", "strike_id": "s", "session_id": "x"}),
        ("users.appeals", "get", {}),
        ("users.appeals", "get", {"appeal_id": "a", "strike_id": "s"}),
        ("users.properties", "get", {}),
        ("users.properties", "get", {"user_id": "u", "ip": "203.0.113.10"}),
    ],
)
async def test_exactly_one_identifier(
    call: Call, api: MockAPI, resource: str, method: str, kwargs: dict[str, Any]
) -> None:
    with pytest.raises(ValueError, match="exactly one of"):
        await call(resource, method, **kwargs)
    assert api.requests == []


async def test_properties_get_uses_the_client_environment(call: Call, api: MockAPI) -> None:
    api.json(200, {"plan": "pro", "seats": 3})
    api.json(200, {})
    properties = await call("users.properties", "get", email="user@example.com")
    assert (api.last.method, api.last.url.path, dict(api.last.url.params)) == (
        "GET",
        "/api/user/properties",
        {"email": "user@example.com", "environment_id": "env_test"},
    )
    assert properties == {"plan": "pro", "seats": 3}
    await call("users.properties", "get", ip="203.0.113.10", environment_id="env_other")
    assert dict(api.last.url.params) == {"ip": "203.0.113.10", "environment_id": "env_other"}


async def test_properties_update_keeps_null_to_remove_a_key(call: Call, api: MockAPI) -> None:
    api.json(200, {"users": [{"user_id": "user-1", "properties": {"plan": "pro"}}], "not_found": ["user-2"]})
    result = await call(
        "users.properties",
        "update",
        [
            UserProperties(user_id="user-1", properties={"plan": "pro", "trial": None}),
            UserProperties(user_id="user-2", properties={"plan": "free"}),
        ],
    )
    assert (api.last.method, api.last.url.path) == ("POST", "/api/user/properties")
    assert api.last_json() == {
        "users": [
            {"user_id": "user-1", "properties": {"plan": "pro", "trial": None}},
            {"user_id": "user-2", "properties": {"plan": "free"}},
        ],
        "environment_id": "env_test",
    }
    assert result.not_found == ["user-2"]
