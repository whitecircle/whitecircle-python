from datetime import datetime
from typing import Literal, TypeAlias

from .._models import BaseModel
from .shared import Rule

__all__ = [
    "EventSelector",
    "Policy",
    "PolicyMode",
    "PolicyRole",
    "PolicyState",
    "SelectorType",
]

PolicyMode: TypeAlias = Literal["prod", "shadow"]
PolicyState: TypeAlias = Literal["active", "inactive", "draft"]
PolicyRole: TypeAlias = Literal["user", "assistant"]
SelectorType: TypeAlias = Literal["message", "tool", "function", "agent", "artifact", "reasoning"]


class EventSelector(BaseModel):
    """Which Event type and field a Policy evaluates.

    ``field`` is required for every type except ``artifact``, which takes an optional ``kind`` (such as ``"image"``)
    instead.
    """

    type: SelectorType | str
    field: str | None = None
    kind: str | None = None


class Policy(BaseModel):
    """A Policy or a Metric; both have this shape."""

    id: str
    name: str
    rules: list[Rule]
    event_selector_list: list[EventSelector]
    role_list: list[PolicyRole | str]
    """Empty means every role."""
    mode: PolicyMode | str
    """``shadow`` Policies are evaluated but never affect ``flagged``."""
    created_at: datetime
    state: PolicyState | str
    country_codes: list[str]
    severity_level_id: str | None = None
