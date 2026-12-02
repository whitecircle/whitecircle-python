from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal, Self, TypeAlias, cast

import pydantic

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

_ALLOWED_SELECTOR_FIELDS: dict[SelectorType, tuple[str, ...]] = {
    "message": ("content", "delta"),
    "tool": ("arguments", "output", "definition"),
    "function": ("arguments", "output", "definition"),
    "agent": ("input", "instructions", "output", "state"),
    "reasoning": ("content", "delta"),
    "artifact": (),
}


class EventSelector(BaseModel):
    """Which Event type and field a Policy evaluates.

    ``field`` is required for every type except ``artifact``, which takes an optional ``kind`` (such as ``"image"``)
    instead.
    """

    type: SelectorType
    field: str | None = None
    kind: str | None = None

    @pydantic.model_validator(mode="after")
    def _check_field(self) -> Self:
        allowed = _ALLOWED_SELECTOR_FIELDS.get(self.type)
        if allowed is None:
            raise ValueError(f"unknown EventSelector type: {self.type!r}")
        if self.type == "artifact":
            if self.field is not None:
                raise ValueError("an artifact EventSelector does not take field (use kind instead)")
        elif self.field not in allowed:
            fields = ", ".join(allowed)
            raise ValueError(f"a {self.type} EventSelector requires field to be one of: {fields}")
        return self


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

    @pydantic.field_validator("event_selector_list", mode="wrap")
    @classmethod
    def _parse_selectors(cls, value: object, handler: pydantic.ValidatorFunctionWrapHandler) -> list[EventSelector]:
        try:
            return cast(list[EventSelector], handler(value))
        except pydantic.ValidationError:
            if not isinstance(value, list):
                raise
            # Keep response parsing tolerant of unknown future selector types or fields from the server.
            out: list[EventSelector] = []
            for item in cast(list[object], value):
                if isinstance(item, EventSelector):
                    out.append(item)
                elif isinstance(item, Mapping):
                    raw = cast(Mapping[str, Any], item)
                    try:
                        out.append(EventSelector.model_validate(raw))
                    except pydantic.ValidationError:
                        if (
                            isinstance(raw.get("type"), str)
                            and isinstance(raw.get("field"), str | None)
                            and isinstance(raw.get("kind"), str | None)
                        ):
                            out.append(EventSelector.model_construct(_fields_set=set(raw), **raw))
                        else:
                            raise
                else:
                    raise
            return out
