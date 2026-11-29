import pytest

from whitecircle import NotFoundError, field
from whitecircle.types import Policy

from ..conftest import Call
from .conftest import assert_known_fields, assert_same_stored

pytestmark = pytest.mark.live


async def test_lifecycle(
    call: Call, created: list[tuple[str, str]], tag: str, environment_id: str, policy: Policy
) -> None:
    expression = (field("sdk_live") == tag) & field("user.plan").is_in(["pro", "team"])
    made = await call(
        "conditions",
        "create",
        name=f"{tag}-condition",
        conditions=expression,
        description="created by the SDK live tests",
        environment_ids=[environment_id],
        policy_ids=[policy.id],
        state="Draft",
    )
    created.append(("conditions", made.id))
    assert_known_fields(made)
    assert (made.state, made.environment_ids, made.policy_ids, made.metric_ids) == (
        "Draft",
        [environment_id],
        [policy.id],
        [],
    )
    assert made.conditions == expression.to_dict()

    assert_same_stored(await call("conditions", "get", made.id), made)

    updated = await call("conditions", "update", made.id, description="updated")
    assert_known_fields(updated)
    assert (updated.description, updated.state, updated.policy_ids) == ("updated", "Draft", [policy.id])
    assert updated.revision_id != made.revision_id
    assert made.id in {
        item.id for item in await call("conditions", "list", environment_id=environment_id, state="Draft")
    }

    deleted = await call("conditions", "delete", made.id)
    assert deleted.state == "Inactive"
    assert made.id in {item.id for item in await call("conditions", "list", state="Inactive")}
    with pytest.raises(NotFoundError):
        await call("conditions", "delete", made.id)
