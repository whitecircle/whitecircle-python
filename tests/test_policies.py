import pytest

from whitecircle import EventSelector, Rule
from whitecircle.types import Policy

from .conftest import Call, MockAPI

POLICY = {
    "id": "pol_1",
    "name": "No PII",
    "rules": [{"id": "11111111-1111-4111-8111-111111111111", "flagged_content": "Sharing PII"}],
    "content_type": "any",
    "event_selector_list": [{"type": "message"}],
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
        event_selector_list=[EventSelector(type="tool", field="output")],
        mode="shadow",
    )
    assert isinstance(policy, Policy)
    assert (api.last.method, api.last.url.path) == ("POST", f"{prefix}/create")
    assert api.last_json() == {
        "name": "No PII",
        "rules": [{"flagged_content": "Sharing PII"}, {"allowed_content": "Order numbers"}],
        "event_selector_list": [{"type": "tool", "field": "output"}],
        "mode": "shadow",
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
    await call("policies", "update", "pol_1", name=None, rules=None, mode="prod")
    assert api.last_json() == {"id": "pol_1", "mode": "prod"}


async def test_update_clears_severity_level_only_when_asked(call: Call, api: MockAPI) -> None:
    api.json(200, POLICY)
    api.json(200, POLICY)
    await call("metrics", "update", "met_1", severity_level_id=None)
    assert api.last.url.path == "/api/metric/update"
    assert api.last_json() == {"id": "met_1", "severity_level_id": None}
    await call("metrics", "update", "met_1", severity_level_id="sev_1")
    assert api.last_json() == {"id": "met_1", "severity_level_id": "sev_1"}


async def test_delete_get_and_list(call: Call, api: MockAPI) -> None:
    api.json(200, POLICY)
    api.json(200, POLICY)
    api.json(200, [POLICY, POLICY])
    await call("policies", "delete", "pol_1")
    assert (api.last.method, api.last.url.path, api.last_json()) == ("POST", "/api/policy/delete", {"id": "pol_1"})
    await call("policies", "get", "pol_1")
    assert (api.last.method, api.last.url.raw_path) == ("GET", b"/api/policy/get_by_id?id=pol_1")
    policies = await call("policies", "list", mode="shadow")
    assert api.last.url.raw_path == b"/api/policy/list?mode=shadow"
    assert [policy.id for policy in policies] == ["pol_1", "pol_1"]
    assert policies[0].rules[0].flagged_content == "Sharing PII"


async def test_policy_routes_never_get_an_environment(call: Call, api: MockAPI) -> None:
    api.json(200, [])
    await call("policies", "list")
    assert api.last.url.raw_path == b"/api/policy/list"
