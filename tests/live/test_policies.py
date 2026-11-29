import uuid

import pytest

from whitecircle import NotFoundError, Rule, WhiteCircle

from ..conftest import Call
from .conftest import assert_known_fields, assert_same_stored

pytestmark = pytest.mark.live


@pytest.mark.parametrize("resource", ["policies", "metrics"])
async def test_lifecycle(call: Call, created: list[tuple[str, str]], tag: str, resource: str) -> None:
    name = f"{tag}-{resource}"
    made = await call(resource, "create", name=name, rules=[Rule.flag("Talks about the weather")], mode="shadow")
    created.append((resource, made.id))
    assert_known_fields(made)
    assert (made.name, made.mode, made.state) == (name, "shadow", "active")
    assert made.rules[0].flagged_content == "Talks about the weather"
    assert made.rules[0].id

    assert_same_stored(await call(resource, "get", made.id), made)

    updated = await call(
        resource, "update", made.id, name=f"{name}-renamed", rules=[*made.rules, Rule.allow("Small talk")]
    )
    assert_known_fields(updated)
    assert (updated.name, updated.mode) == (f"{name}-renamed", "shadow")
    assert updated.rules[0].id == made.rules[0].id
    assert [rule.allowed_content for rule in updated.rules] == [None, "Small talk"]

    assert made.id in {item.id for item in await call(resource, "list", mode="shadow")}

    deleted = await call(resource, "delete", made.id)
    assert deleted.state == "inactive"
    assert (await call(resource, "get", made.id)).state == "inactive"
    assert made.id not in {item.id for item in await call(resource, "list", mode="shadow")}


def test_update_keeps_or_clears_the_severity_level(
    client: WhiteCircle, created: list[tuple[str, str]], tag: str
) -> None:
    severity = next((item.severity_level_id for item in client.policies.list() if item.severity_level_id), None)
    if severity is None:
        pytest.skip("no Policy in this account has a severity level to copy")
    made = client.policies.create(
        name=f"{tag}-severity", rules=[Rule.flag("Talks about the weather")], mode="shadow", severity_level_id=severity
    )
    created.append(("policies", made.id))
    assert made.severity_level_id == severity
    assert client.policies.update(made.id, name=f"{tag}-severity-renamed").severity_level_id == severity
    assert client.policies.update(made.id, severity_level_id=None).severity_level_id is None


async def test_get_unknown_raises_not_found(call: Call) -> None:
    with pytest.raises(NotFoundError):
        await call("policies", "get", str(uuid.uuid4()))
