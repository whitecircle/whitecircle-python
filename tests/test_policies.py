import pytest
from pydantic import ValidationError

import whitecircle
from whitecircle import EventSelector, Rule, types
from whitecircle.types import Policy
from whitecircle.types import policies as policy_types

from .conftest import Call, MockAPI

POLICY = {
    "id": "pol_1",
    "name": "No PII",
    "rules": [{"id": "11111111-1111-4111-8111-111111111111", "flagged_content": "Sharing PII"}],
    "content_type": "any",
    "event_selector_list": [{"type": "message", "field": "content"}],
    "role_list": [],
    "applies_to": "any",
    "mode": "prod",
    "created_at": "2026-06-01T12:00:00Z",
    "state": "active",
    "country_codes": [],
}


@pytest.mark.parametrize(("resource", "prefix"), [("policies", "/api/policy"), ("metrics", "/api/metric")])
async def test_create_sends_rules_without_ids_or_unknown_keys(
    call: Call, api: MockAPI, resource: str, prefix: str
) -> None:
    api.json(200, POLICY)
    copied = Rule.model_validate({"id": "r1", "flagged_content": "Sharing PII", "revision_id": "rev"})
    policy = await call(
        resource,
        "create",
        name="No PII",
        rules=[copied, Rule.allow("Order numbers")],
        event_selector_list=[EventSelector(type="tool", field="output"), EventSelector(type="artifact", kind="image")],
        role_list=[],
        mode="shadow",
        country_codes=["DE", "FR"],
        severity_level_id="sev_1",
    )
    assert isinstance(policy, Policy)
    assert (api.last.method, api.last.url.path) == ("POST", f"{prefix}/create")
    assert api.last_json() == {
        "name": "No PII",
        "rules": [{"flagged_content": "Sharing PII"}, {"allowed_content": "Order numbers"}],
        "event_selector_list": [{"type": "tool", "field": "output"}, {"type": "artifact", "kind": "image"}],
        "role_list": [],
        "mode": "shadow",
        "country_codes": ["DE", "FR"],
        "severity_level_id": "sev_1",
    }


async def test_update_keeps_rule_ids_and_gives_new_rules_one(call: Call, api: MockAPI) -> None:
    api.json(200, POLICY)
    await call("policies", "update", "pol_1", rules=[Rule.flag("Sharing PII", id="r1"), Rule.allow("Store hours")])
    assert (api.last.method, api.last.url.path) == ("POST", "/api/policy/update")
    body = api.last_json()
    assert body["id"] == "pol_1"
    assert body["rules"][0] == {"id": "r1", "flagged_content": "Sharing PII"}
    assert set(body["rules"][1]) == {"id", "allowed_content"}
    assert body["rules"][1]["id"] != "r1"


async def test_update_sends_only_given_fields(call: Call, api: MockAPI) -> None:
    api.json(200, POLICY)
    await call(
        "policies",
        "update",
        "pol_1",
        name=None,
        rules=None,
        event_selector_list=[EventSelector(type="tool", field="arguments")],
        role_list=["assistant"],
        country_codes=["US"],
        mode="prod",
    )
    assert api.last_json() == {
        "id": "pol_1",
        "event_selector_list": [{"type": "tool", "field": "arguments"}],
        "role_list": ["assistant"],
        "country_codes": ["US"],
        "mode": "prod",
    }


async def test_update_clears_severity_level_only_when_asked(call: Call, api: MockAPI) -> None:
    api.json(200, POLICY)
    api.json(200, POLICY)
    await call("metrics", "update", "met_1", severity_level_id=None)
    assert api.last.url.path == "/api/metric/update"
    assert api.last_json() == {"id": "met_1", "severity_level_id": None}
    await call("metrics", "update", "met_1", severity_level_id="sev_1")
    assert api.last_json() == {"id": "met_1", "severity_level_id": "sev_1"}


@pytest.mark.parametrize(("resource", "prefix"), [("policies", "/api/policy"), ("metrics", "/api/metric")])
async def test_delete_get_and_list(call: Call, api: MockAPI, resource: str, prefix: str) -> None:
    api.json(200, POLICY)
    api.json(200, POLICY)
    api.json(200, [POLICY, POLICY])
    await call(resource, "delete", "pol_1")
    assert (api.last.method, api.last.url.path, api.last_json()) == ("POST", f"{prefix}/delete", {"id": "pol_1"})
    await call(resource, "get", "pol_1")
    assert (api.last.method, api.last.url.raw_path) == ("GET", f"{prefix}/get_by_id?id=pol_1".encode())
    items = await call(resource, "list", mode="shadow")
    assert api.last.url.raw_path == f"{prefix}/list?mode=shadow".encode()
    assert [item.id for item in items] == ["pol_1", "pol_1"]
    assert items[0].rules[0].flagged_content == "Sharing PII"


async def test_policy_routes_never_get_an_environment(call: Call, api: MockAPI) -> None:
    api.json(200, [])
    await call("policies", "list")
    assert api.last.url.raw_path == b"/api/policy/list"


def test_policy_parses_server_payload_carrying_removed_targeting_fields() -> None:
    policy = Policy.model_validate(POLICY)
    assert policy.id == "pol_1"
    assert policy.role_list == []
    assert "applies_to" not in Policy.model_fields
    assert "content_type" not in Policy.model_fields
    assert policy.model_extra == {"content_type": "any", "applies_to": "any"}
    for name in ("AppliesTo", "ContentType"):
        assert not hasattr(whitecircle, name)
        assert not hasattr(types, name)
        assert not hasattr(policy_types, name)


@pytest.mark.parametrize("resource", ["policies", "metrics"])
@pytest.mark.parametrize(("param", "value"), [("applies_to", "output"), ("content_type", "any")])
async def test_removed_targeting_parameters_raise_type_error(call: Call, resource: str, param: str, value: str) -> None:
    with pytest.raises(TypeError, match=param):
        await call(resource, "create", name="No PII", rules=[Rule.flag("Sharing PII")], **{param: value})
    with pytest.raises(TypeError, match=param):
        await call(resource, "update", "pol_1", **{param: value})
    with pytest.raises(TypeError, match=param):
        await call(resource, "list", **{param: value})


@pytest.mark.parametrize("resource", ["policies", "metrics"])
async def test_create_requires_non_empty_rules(call: Call, api: MockAPI, resource: str) -> None:
    with pytest.raises(TypeError, match="rules"):
        await call(resource, "create", name="No PII")
    with pytest.raises(ValueError, match="at least one Rule"):
        await call(resource, "create", name="No PII", rules=[])
    assert not api.requests


@pytest.mark.parametrize("bad_type", ["reset", "unknown"])
def test_event_selector_rejects_unknown_type(bad_type: str) -> None:
    with pytest.raises(ValidationError):
        EventSelector.model_validate({"type": bad_type, "field": "content"})


@pytest.mark.parametrize(
    ("selector_type", "expected_fields"),
    [
        ("message", "content, delta"),
        ("tool", "arguments, output, definition"),
        ("function", "arguments, output, definition"),
        ("agent", "input, instructions, output, state"),
        ("reasoning", "content, delta"),
    ],
)
def test_event_selector_requires_allowed_field_for_non_artifact(selector_type: str, expected_fields: str) -> None:
    with pytest.raises(ValueError, match=expected_fields):
        EventSelector.model_validate({"type": selector_type})
    with pytest.raises(ValueError, match=expected_fields):
        EventSelector.model_validate({"type": selector_type, "field": "invalid"})


def test_event_selector_rejects_field_on_artifact() -> None:
    with pytest.raises(ValueError, match="artifact EventSelector does not take field"):
        EventSelector(type="artifact", field="content")
    assert EventSelector(type="artifact").model_dump(exclude_unset=True) == {"type": "artifact"}
    assert EventSelector(type="artifact", kind="image").model_dump(exclude_unset=True) == {
        "type": "artifact",
        "kind": "image",
    }


def test_policy_parses_unknown_future_selector_types_and_fields() -> None:
    payload = {
        **POLICY,
        "event_selector_list": [
            {"type": "message", "field": "content"},
            {"type": "future_surface", "field": "summary", "extra_attr": 1},
            {"type": "message", "field": "future_field"},
        ],
    }
    policy = Policy.model_validate(payload)
    assert [(s.type, s.field) for s in policy.event_selector_list] == [
        ("message", "content"),
        ("future_surface", "summary"),
        ("message", "future_field"),
    ]
    assert policy.event_selector_list[1].model_extra == {"extra_attr": 1}

    rebuilt = Policy(
        id=policy.id,
        name=policy.name,
        rules=policy.rules,
        event_selector_list=policy.event_selector_list,
        role_list=policy.role_list,
        mode=policy.mode,
        created_at=policy.created_at,
        state=policy.state,
        country_codes=policy.country_codes,
    )
    assert [(s.type, s.field) for s in rebuilt.event_selector_list] == [
        ("message", "content"),
        ("future_surface", "summary"),
        ("message", "future_field"),
    ]
    assert rebuilt.event_selector_list[1].model_extra == {"extra_attr": 1}


@pytest.mark.parametrize(
    "bad_item",
    [
        {"field": "content"},
        {"type": 123, "field": "content"},
        "message",
        {"type": "future_surface", "field": 123},
        {"type": "message", "field": 123},
        {"type": "future_surface", "kind": 123},
    ],
)
def test_policy_rejects_malformed_selectors(bad_item: object) -> None:
    with pytest.raises(ValidationError):
        Policy.model_validate({**POLICY, "event_selector_list": [bad_item]})
