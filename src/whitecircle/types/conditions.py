from datetime import datetime
from typing import Any, Literal, TypeAlias

from .._models import BaseModel

__all__ = ["Condition", "ConditionState"]

ConditionState: TypeAlias = Literal["Active", "Inactive", "Draft"]


class Condition(BaseModel):
    """Selects which Policies and Metrics run for an Event by matching its metadata."""

    id: str
    revision_id: str
    name: str
    description: str
    conditions: Any
    state: ConditionState | str
    created_at: datetime
    updated_at: datetime
    environment_ids: list[str]
    policy_ids: list[str]
    metric_ids: list[str]
