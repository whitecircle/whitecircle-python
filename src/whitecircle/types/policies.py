from datetime import datetime
from typing import Literal, TypeAlias

from .._models import BaseModel
from .shared import Rule

__all__ = [
    "AppliesTo",
    "ContentType",
    "EventSelector",
    "Policy",
    "PolicyMode",
    "PolicyRole",
    "PolicyState",
    "SelectorType",
]

ContentType: TypeAlias = Literal["session", "artifact", "any"]
AppliesTo: TypeAlias = Literal["input", "output", "any"]
PolicyMode: TypeAlias = Literal["prod", "shadow"]
PolicyState: TypeAlias = Literal["active", "inactive", "draft"]
PolicyRole: TypeAlias = Literal["user", "assistant"]
SelectorType: TypeAlias = Literal["message", "tool", "function", "agent", "artifact", "reasoning", "reset"]


class EventSelector(BaseModel):
    """Which Event type, and optionally which field, a Policy evaluates."""

    type: SelectorType | str
    field: str | None = None
    kind: str | None = None


class Policy(BaseModel):
    """A Policy or a Metric; both have this shape."""

    id: str
    name: str
    rules: list[Rule]
    content_type: ContentType | str
    event_selector_list: list[EventSelector]
    role_list: list[PolicyRole | str]
    """Empty means every role."""
    applies_to: AppliesTo | str
    mode: PolicyMode | str
    """``shadow`` Policies are evaluated but never affect ``flagged``."""
    created_at: datetime
    state: PolicyState | str
    country_codes: list[str]
    severity_level_id: str | None = None
