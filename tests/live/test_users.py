import uuid
from typing import Any

import pytest

from whitecircle import AsyncWhiteCircle, ConflictError, Event, NotFoundError, Rule, WhiteCircle
from whitecircle.types import UserProperties

from .conftest import LIVE_ENV, assert_known_fields

pytestmark = pytest.mark.live

# Strikes, appeals and properties stay on the sandbox users afterwards: there is no API to remove them.
user_writes = pytest.mark.skipif(
    not LIVE_ENV.get("WHITECIRCLE_LIVE_USER_WRITES"),
    reason="set WHITECIRCLE_LIVE_USER_WRITES=1 to record strikes, appeals and properties on a test user",
)


def test_risk_of_a_user_without_strikes(client: WhiteCircle, tag: str) -> None:
    risk = client.users.risk(user_id=f"{tag}-nobody")
    assert_known_fields(risk)
    assert (risk.total_strike_points, risk.strikes, risk.action, risk.action_expires_at) == (0, [], None, None)


async def test_lookups_of_unknown_users_raise_not_found(async_client: AsyncWhiteCircle, tag: str) -> None:
    with pytest.raises(NotFoundError):
        await async_client.users.properties.get(user_id=f"{tag}-nobody")
    with pytest.raises(NotFoundError):
        await async_client.users.appeals.get(appeal_id=str(uuid.uuid4()))


@user_writes
def test_properties_strike_and_appeal(
    client: WhiteCircle, created: list[tuple[str, str]], tag: str, metadata: dict[str, Any]
) -> None:
    user_id = metadata["user"]["id"]
    session = f"{tag}-strike-session"
    client.events.check(Event.user("Hello", metadata=metadata), external_session_id=session)

    updated = client.users.properties.update(
        [
            UserProperties(user_id=user_id, properties={"plan": "pro", "seats": 3}),
            UserProperties(user_id=f"{tag}-nobody", properties={}),
        ]
    )
    assert_known_fields(updated)
    assert updated.not_found == [f"{tag}-nobody"]
    assert client.users.properties.get(user_id=user_id) == {"plan": "pro", "seats": 3}
    client.users.properties.update([UserProperties(user_id=user_id, properties={"seats": None})])
    assert client.users.properties.get(user_id=user_id) == {"plan": "pro"}

    severity = next((item.severity_level_id for item in client.policies.list() if item.severity_level_id), None)
    if severity is None:
        pytest.skip("no Policy in this account has a severity level to copy")
    policy = client.policies.create(
        name=f"{tag}-strikes", rules=[Rule.flag("Threats")], mode="shadow", severity_level_id=severity
    )
    created.append(("policies", policy.id))

    strike = client.users.strikes.create(
        policy_id=policy.id, severity_level_id=severity, user_id=user_id, external_session_id=session
    )
    assert_known_fields(strike)
    assert (strike.strike.reason, strike.strike.policy.id) == ("manual", policy.id)

    risk = client.users.risk(user_id=user_id)
    assert_known_fields(risk)
    assert strike.strike.internal_session_id in {item.internal_session_id for item in risk.strikes}
    assert risk.total_strike_points >= strike.strike.points

    appeal = client.users.appeals.create(reason="SDK live test", session_id=strike.strike.internal_session_id)
    assert_known_fields(appeal)
    status = client.users.appeals.get(appeal_id=appeal.appeal_id)
    assert_known_fields(status)
    assert status.appeal_id == appeal.appeal_id
    with pytest.raises(ConflictError):
        client.users.appeals.create(reason="again", session_id=strike.strike.internal_session_id)
