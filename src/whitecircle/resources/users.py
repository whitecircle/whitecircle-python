from functools import cached_property

from .._resource import AsyncAPIResource, SyncAPIResource
from .._types import NotGiven, SequenceNotStr, Timeout, not_given
from ..types.users import (
    Appeal,
    AppealCreateResult,
    StrikeCreateResult,
    UserProperties,
    UserPropertiesUpdateResult,
    UserPropertyValue,
    UserRisk,
)

__all__ = [
    "Appeals",
    "AsyncAppeals",
    "AsyncProperties",
    "AsyncStrikes",
    "AsyncUsers",
    "Properties",
    "Strikes",
    "Users",
]


def _exactly_one(**values: object) -> None:
    if sum(value is not None for value in values.values()) != 1:
        raise ValueError(f"Pass exactly one of {', '.join(values)}.")


def _risk_params(email: str | None, user_id: str | None) -> dict[str, object]:
    _exactly_one(email=email, user_id=user_id)
    return {"email": email, "id": user_id}


def _strike_body(
    policy_id: str,
    severity_level_id: str,
    email: str | None,
    user_id: str | None,
    internal_session_id: str | None,
    external_session_id: str | None,
) -> dict[str, object]:
    _exactly_one(email=email, user_id=user_id)
    _exactly_one(internal_session_id=internal_session_id, external_session_id=external_session_id)
    return {
        "policy_id": policy_id,
        "severity_level_id": severity_level_id,
        "email": email,
        "id": user_id,
        "internal_session_id": internal_session_id,
        "external_session_id": external_session_id,
    }


def _appeal_body(reason: str, strike_id: str | None, session_id: str | None) -> dict[str, object]:
    _exactly_one(strike_id=strike_id, session_id=session_id)
    return {"reason": reason, "strike_id": strike_id, "session_id": session_id}


def _appeal_params(appeal_id: str | None, strike_id: str | None, session_id: str | None) -> dict[str, object]:
    _exactly_one(appeal_id=appeal_id, strike_id=strike_id, session_id=session_id)
    return {"appeal_id": appeal_id, "strike_id": strike_id, "session_id": session_id}


def _properties_params(
    user_id: str | None, email: str | None, ip: str | None, environment_id: str | None
) -> dict[str, object]:
    _exactly_one(user_id=user_id, email=email, ip=ip)
    return {"id": user_id, "email": email, "ip": ip, "environment_id": environment_id}


class Strikes(SyncAPIResource):
    def create(
        self,
        *,
        policy_id: str,
        severity_level_id: str,
        email: str | None = None,
        user_id: str | None = None,
        internal_session_id: str | None = None,
        external_session_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> StrikeCreateResult:
        """Record a manual strike against a session of the user.

        ``severity_level_id`` must be the Policy's current ``severity_level_id``. Pass exactly one of ``email`` or
        ``user_id`` and exactly one of the session IDs. API keys attached to several Environments get a 400 here.
        """
        body = _strike_body(policy_id, severity_level_id, email, user_id, internal_session_id, external_session_id)
        return self._post("/api/user/strike", body=body, timeout=timeout, cast_to=StrikeCreateResult)


class Appeals(SyncAPIResource):
    def create(
        self,
        *,
        reason: str,
        strike_id: str | None = None,
        session_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> AppealCreateResult:
        """``session_id`` is the strike's ``internal_session_id``. A strike takes one appeal; a second is a 409."""
        return self._post(
            "/api/user/strike/appeal",
            body=_appeal_body(reason, strike_id, session_id),
            timeout=timeout,
            cast_to=AppealCreateResult,
        )

    def get(
        self,
        *,
        appeal_id: str | None = None,
        strike_id: str | None = None,
        session_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Appeal:
        return self._get(
            "/api/user/strike/appeal",
            params=_appeal_params(appeal_id, strike_id, session_id),
            timeout=timeout,
            cast_to=Appeal,
        )


class Properties(SyncAPIResource):
    def get(
        self,
        *,
        user_id: str | None = None,
        email: str | None = None,
        ip: str | None = None,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> dict[str, UserPropertyValue]:
        params = _properties_params(user_id, email, ip, self._client._environment(environment_id, required=False))
        return self._get("/api/user/properties", params=params, timeout=timeout, cast_to=dict[str, UserPropertyValue])

    def update(
        self,
        users: SequenceNotStr[UserProperties],
        *,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> UserPropertiesUpdateResult:
        """Merge properties into 1 to 100 existing users. Unknown users are listed in ``not_found``."""
        body = {"users": users, "environment_id": self._client._environment(environment_id, required=False)}
        return self._post("/api/user/properties", body=body, timeout=timeout, cast_to=UserPropertiesUpdateResult)


class Users(SyncAPIResource):
    @cached_property
    def strikes(self) -> Strikes:
        return Strikes(self._client)

    @cached_property
    def appeals(self) -> Appeals:
        return Appeals(self._client)

    @cached_property
    def properties(self) -> Properties:
        return Properties(self._client)

    def risk(
        self,
        *,
        email: str | None = None,
        user_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> UserRisk:
        """Active strikes and the effective action, across every Environment of the team."""
        return self._get("/api/user/risk", params=_risk_params(email, user_id), timeout=timeout, cast_to=UserRisk)


class AsyncStrikes(AsyncAPIResource):
    async def create(
        self,
        *,
        policy_id: str,
        severity_level_id: str,
        email: str | None = None,
        user_id: str | None = None,
        internal_session_id: str | None = None,
        external_session_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> StrikeCreateResult:
        """Record a manual strike against a session of the user.

        ``severity_level_id`` must be the Policy's current ``severity_level_id``. Pass exactly one of ``email`` or
        ``user_id`` and exactly one of the session IDs. API keys attached to several Environments get a 400 here.
        """
        body = _strike_body(policy_id, severity_level_id, email, user_id, internal_session_id, external_session_id)
        return await self._post("/api/user/strike", body=body, timeout=timeout, cast_to=StrikeCreateResult)


class AsyncAppeals(AsyncAPIResource):
    async def create(
        self,
        *,
        reason: str,
        strike_id: str | None = None,
        session_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> AppealCreateResult:
        """``session_id`` is the strike's ``internal_session_id``. A strike takes one appeal; a second is a 409."""
        return await self._post(
            "/api/user/strike/appeal",
            body=_appeal_body(reason, strike_id, session_id),
            timeout=timeout,
            cast_to=AppealCreateResult,
        )

    async def get(
        self,
        *,
        appeal_id: str | None = None,
        strike_id: str | None = None,
        session_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Appeal:
        return await self._get(
            "/api/user/strike/appeal",
            params=_appeal_params(appeal_id, strike_id, session_id),
            timeout=timeout,
            cast_to=Appeal,
        )


class AsyncProperties(AsyncAPIResource):
    async def get(
        self,
        *,
        user_id: str | None = None,
        email: str | None = None,
        ip: str | None = None,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> dict[str, UserPropertyValue]:
        params = _properties_params(user_id, email, ip, self._client._environment(environment_id, required=False))
        return await self._get(
            "/api/user/properties", params=params, timeout=timeout, cast_to=dict[str, UserPropertyValue]
        )

    async def update(
        self,
        users: SequenceNotStr[UserProperties],
        *,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> UserPropertiesUpdateResult:
        """Merge properties into 1 to 100 existing users. Unknown users are listed in ``not_found``."""
        body = {"users": users, "environment_id": self._client._environment(environment_id, required=False)}
        return await self._post("/api/user/properties", body=body, timeout=timeout, cast_to=UserPropertiesUpdateResult)


class AsyncUsers(AsyncAPIResource):
    @cached_property
    def strikes(self) -> AsyncStrikes:
        return AsyncStrikes(self._client)

    @cached_property
    def appeals(self) -> AsyncAppeals:
        return AsyncAppeals(self._client)

    @cached_property
    def properties(self) -> AsyncProperties:
        return AsyncProperties(self._client)

    async def risk(
        self,
        *,
        email: str | None = None,
        user_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> UserRisk:
        """Active strikes and the effective action, across every Environment of the team."""
        return await self._get("/api/user/risk", params=_risk_params(email, user_id), timeout=timeout, cast_to=UserRisk)
