from whitecircle import field
from whitecircle.types import Condition

from .conftest import Call, MockAPI

CONDITION_ID = "019f0000-0000-7000-8000-000000000001"
CONDITION = {
    "id": CONDITION_ID,
    "revision_id": "019f0000-0000-7000-8000-0000000000f1",
    "name": "EU users",
    "description": "",
    "conditions": {
        "type": "group",
        "conditions": [{"type": "condition", "field": "user.region", "operator": "eq", "value": "eu"}],
    },
    "state": "Active",
    "created_at": "2026-06-01T12:00:00Z",
    "updated_at": "2026-06-01T12:00:00Z",
    "environment_ids": ["env_test"],
    "policy_ids": ["pol_1"],
    "metric_ids": [],
}


async def test_create_compiles_an_expression(call: Call, api: MockAPI) -> None:
    api.json(200, CONDITION)
    condition = await call(
        "conditions",
        "create",
        name="EU adults",
        conditions=(field("user.region") == "eu") & (field("user.age") >= 18),
        environment_ids=["env_test"],
        policy_ids=["pol_1"],
    )
    assert isinstance(condition, Condition)
    assert (api.last.method, api.last.url.path) == ("POST", "/api/condition/create")
    assert api.last_json() == {
        "name": "EU adults",
        "conditions": {
            "type": "group",
            "conditions": [
                {"type": "condition", "field": "user.region", "operator": "eq", "value": "eu"},
                {"type": "condition", "field": "user.age", "operator": "gte", "value": 18},
            ],
        },
        "environment_ids": ["env_test"],
        "policy_ids": ["pol_1"],
    }


async def test_create_takes_a_dict_or_nothing(call: Call, api: MockAPI) -> None:
    api.json(200, CONDITION)
    api.json(200, CONDITION)
    raw = {"type": "condition", "field": "plan", "operator": "in", "value": ["pro"]}
    await call("conditions", "create", name="Pro", conditions=raw)
    assert api.last_json() == {"name": "Pro", "conditions": raw}
    await call("conditions", "create", name="Everything", state="Draft")
    assert api.last_json() == {"name": "Everything", "state": "Draft"}


async def test_update_sends_only_given_fields_and_empty_lists(call: Call, api: MockAPI) -> None:
    api.json(200, CONDITION)
    await call("conditions", "update", CONDITION_ID, name=None, conditions=field("user.id").exists(), policy_ids=[])
    assert (api.last.method, api.last.url.path) == ("POST", "/api/condition/update")
    assert api.last_json() == {
        "id": CONDITION_ID,
        "conditions": {"type": "condition", "field": "user.id", "operator": "exists"},
        "policy_ids": [],
    }


async def test_delete_get_and_list(call: Call, api: MockAPI) -> None:
    api.json(200, CONDITION)
    api.json(200, CONDITION)
    api.json(200, [CONDITION])
    await call("conditions", "delete", CONDITION_ID)
    assert (api.last.url.path, api.last_json()) == ("/api/condition/delete", {"id": CONDITION_ID})
    await call("conditions", "get", "a/b")
    assert (api.last.method, api.last.url.raw_path) == ("GET", b"/api/condition/a%2Fb")
    conditions = await call("conditions", "list", environment_id="env_prod", state="Inactive")
    assert api.last.url.raw_path == b"/api/condition/list?environment_id=env_prod&state=Inactive"
    assert conditions[0].policy_ids == ["pol_1"]


async def test_list_does_not_add_the_client_environment(call: Call, api: MockAPI) -> None:
    api.json(200, [])
    await call("conditions", "list")
    assert api.last.url.raw_path == b"/api/condition/list"
