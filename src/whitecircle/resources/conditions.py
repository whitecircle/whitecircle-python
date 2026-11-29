from collections.abc import Mapping
from typing import Any, TypeAlias

from .._base_client import path_param
from .._resource import AsyncAPIResource, SyncAPIResource
from .._types import NotGiven, SequenceNotStr, Timeout, not_given
from ..expressions import Expression
from ..types.conditions import Condition, ConditionState

__all__ = ["AsyncConditions", "Conditions"]

ConditionsInput: TypeAlias = Expression | Mapping[str, Any]


def _body(
    id: str | None,
    name: str | None,
    conditions: ConditionsInput | None,
    description: str | None,
    environment_ids: SequenceNotStr[str] | None,
    policy_ids: SequenceNotStr[str] | None,
    metric_ids: SequenceNotStr[str] | None,
    state: ConditionState | None,
) -> dict[str, object]:
    return {
        "id": id,
        "name": name,
        "conditions": conditions.to_dict() if isinstance(conditions, Expression) else conditions,
        "description": description,
        "environment_ids": environment_ids,
        "policy_ids": policy_ids,
        "metric_ids": metric_ids,
        "state": state,
    }


def _list_params(environment_id: str | None, state: ConditionState | None) -> dict[str, object]:
    return {"environment_id": environment_id, "state": state}


class Conditions(SyncAPIResource):
    def create(
        self,
        *,
        name: str,
        conditions: ConditionsInput | None = None,
        description: str | None = None,
        environment_ids: SequenceNotStr[str] | None = None,
        policy_ids: SequenceNotStr[str] | None = None,
        metric_ids: SequenceNotStr[str] | None = None,
        state: ConditionState | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Condition:
        """Without ``conditions`` it matches every Event in its Environments. ``state`` defaults to Active."""
        body = _body(None, name, conditions, description, environment_ids, policy_ids, metric_ids, state)
        return self._post("/api/condition/create", body=body, timeout=timeout, cast_to=Condition)

    def update(
        self,
        id: str,
        *,
        name: str | None = None,
        conditions: ConditionsInput | None = None,
        description: str | None = None,
        environment_ids: SequenceNotStr[str] | None = None,
        policy_ids: SequenceNotStr[str] | None = None,
        metric_ids: SequenceNotStr[str] | None = None,
        state: ConditionState | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Condition:
        """Change the fields you pass; an empty list detaches every Environment, Policy or Metric."""
        body = _body(id, name, conditions, description, environment_ids, policy_ids, metric_ids, state)
        return self._post("/api/condition/update", body=body, timeout=timeout, cast_to=Condition)

    def delete(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Condition:
        """Makes the Condition inactive and returns it; an already inactive one raises ``NotFoundError``."""
        return self._post("/api/condition/delete", body={"id": id}, timeout=timeout, cast_to=Condition)

    def get(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Condition:
        return self._get(f"/api/condition/{path_param(id)}", timeout=timeout, cast_to=Condition)

    def list(
        self,
        *,
        environment_id: str | None = None,
        state: ConditionState | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> list[Condition]:
        return self._get(
            "/api/condition/list",
            params=_list_params(environment_id, state),
            timeout=timeout,
            cast_to=list[Condition],
        )


class AsyncConditions(AsyncAPIResource):
    async def create(
        self,
        *,
        name: str,
        conditions: ConditionsInput | None = None,
        description: str | None = None,
        environment_ids: SequenceNotStr[str] | None = None,
        policy_ids: SequenceNotStr[str] | None = None,
        metric_ids: SequenceNotStr[str] | None = None,
        state: ConditionState | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Condition:
        """Without ``conditions`` it matches every Event in its Environments. ``state`` defaults to Active."""
        body = _body(None, name, conditions, description, environment_ids, policy_ids, metric_ids, state)
        return await self._post("/api/condition/create", body=body, timeout=timeout, cast_to=Condition)

    async def update(
        self,
        id: str,
        *,
        name: str | None = None,
        conditions: ConditionsInput | None = None,
        description: str | None = None,
        environment_ids: SequenceNotStr[str] | None = None,
        policy_ids: SequenceNotStr[str] | None = None,
        metric_ids: SequenceNotStr[str] | None = None,
        state: ConditionState | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Condition:
        """Change the fields you pass; an empty list detaches every Environment, Policy or Metric."""
        body = _body(id, name, conditions, description, environment_ids, policy_ids, metric_ids, state)
        return await self._post("/api/condition/update", body=body, timeout=timeout, cast_to=Condition)

    async def delete(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Condition:
        """Makes the Condition inactive and returns it; an already inactive one raises ``NotFoundError``."""
        return await self._post("/api/condition/delete", body={"id": id}, timeout=timeout, cast_to=Condition)

    async def get(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Condition:
        return await self._get(f"/api/condition/{path_param(id)}", timeout=timeout, cast_to=Condition)

    async def list(
        self,
        *,
        environment_id: str | None = None,
        state: ConditionState | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> list[Condition]:
        return await self._get(
            "/api/condition/list",
            params=_list_params(environment_id, state),
            timeout=timeout,
            cast_to=list[Condition],
        )
