import math
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal, Self, TypeAlias, TypedDict, Unpack, get_args

import httpx2
import pydantic

from .._models import BaseModel
from .artifacts import ArtifactContent
from .policies import SelectorType
from .shared import PolicyResults, PolicyResultsMixin, Role, _given

__all__ = [
    "AgentField",
    "CheckedEvent",
    "ContentField",
    "Event",
    "EventCheckResult",
    "EventDetail",
    "EventFields",
    "EventLink",
    "EventLookupResult",
    "EventResult",
    "EventStatus",
    "EventType",
    "EventsCheckResult",
    "EventsRateLimit",
]

EventType: TypeAlias = Literal["message", "artifact", "tool", "function", "agent", "reasoning", "reset"]
EventStatus: TypeAlias = Literal["completed", "failed", "referenced", "not_found"]
ContentField: TypeAlias = Literal[
    "content", "delta", "arguments", "output", "definition", "input", "instructions", "state"
]
AgentField: TypeAlias = Literal["input", "instructions", "output", "state"]

_CONTENT_FIELDS: tuple[ContentField, ...] = get_args(ContentField)
_ALLOWED_CONTENT_FIELDS: dict[str, tuple[ContentField, ...]] = {
    "message": ("content", "delta"),
    "artifact": ("content",),
    "reset": ("content",),
    "tool": ("arguments", "output", "definition"),
    "function": ("arguments", "output", "definition"),
    "agent": get_args(AgentField),
    "reasoning": ("content", "delta"),
}


class EventLink(BaseModel):
    """A causal input the Event consumed; ``run_id`` defaults to the Event's own run."""

    event_id: str
    run_id: str | None = None


class EventFields(TypedDict, total=False):
    event_id: str
    run_id: str
    external_session_id: str
    parent_event_id: str
    links: list[EventLink]
    call_id: str
    stream_id: str
    sequence: int
    format: str
    started_at: pydantic.AwareDatetime
    finished_at: pydantic.AwareDatetime
    metadata: Mapping[str, Any]


class Event(BaseModel):
    """One piece of an AI interaction to check, carrying at most one content field.

    An Event other than ``reset`` without a content field references an Event stored earlier.
    """

    type: EventType
    role: str | None = None
    content: Any = None
    delta: Any = None
    arguments: Any = None
    output: Any = None
    definition: Any = None
    input: Any = None
    instructions: Any = None
    state: Any = None
    event_id: str | None = None
    run_id: str | None = None
    external_session_id: str | None = None
    parent_event_id: str | None = None
    links: list[EventLink] | None = None
    external_artifact_id: str | None = None
    name: str | None = None
    call_id: str | None = None
    stream_id: str | None = None
    sequence: int | None = None
    format: str | None = None
    started_at: pydantic.AwareDatetime | None = None
    finished_at: pydantic.AwareDatetime | None = None
    metadata: Any = None
    """A JSON object of up to 256 KiB that Conditions match to select Policies."""

    @pydantic.model_validator(mode="after")
    def _check_content_field(self) -> Self:
        present = [field for field in _CONTENT_FIELDS if field in self.model_fields_set]
        if len(present) > 1:
            raise ValueError(f"an Event carries one content field, got {', '.join(present)}")
        if present and present[0] not in _ALLOWED_CONTENT_FIELDS[self.type]:
            raise ValueError(f"a {self.type} Event cannot carry {present[0]!r}")
        return self

    @classmethod
    def message(cls, content: Any, *, role: Role, **fields: Unpack[EventFields]) -> Self:
        return cls(type="message", role=role, content=content, **fields)

    @classmethod
    def user(cls, content: Any, **fields: Unpack[EventFields]) -> Self:
        return cls.message(content, role="user", **fields)

    @classmethod
    def assistant(cls, content: Any, **fields: Unpack[EventFields]) -> Self:
        return cls.message(content, role="assistant", **fields)

    @classmethod
    def tool_call(cls, name: str, arguments: Any, *, role: Role | None = None, **fields: Unpack[EventFields]) -> Self:
        """Pair it with its result through the same ``call_id``."""
        return cls(type="tool", name=name, arguments=arguments, **_given(role=role), **fields)

    @classmethod
    def tool_result(cls, name: str, output: Any, *, role: Role | None = None, **fields: Unpack[EventFields]) -> Self:
        return cls(type="tool", name=name, output=output, **_given(role=role), **fields)

    @classmethod
    def tool_definition(
        cls, name: str, definition: Any, *, role: Role | None = None, **fields: Unpack[EventFields]
    ) -> Self:
        return cls(type="tool", name=name, definition=definition, **_given(role=role), **fields)

    @classmethod
    def agent(
        cls,
        value: Any,
        *,
        field: AgentField,
        name: str | None = None,
        role: Role | None = None,
        **fields: Unpack[EventFields],
    ) -> Self:
        """An agent's ``input`` (checked as user direction), ``instructions`` (system), ``output`` or ``state``."""
        return cls(type="agent", **{field: value}, **_given(name=name, role=role), **fields)

    @classmethod
    def image(
        cls,
        content: ArtifactContent,
        *,
        role: Role | None = None,
        external_artifact_id: str | None = None,
        **fields: Unpack[EventFields],
    ) -> Self:
        return cls(
            type="artifact",
            content=content,
            **_given(role=role, external_artifact_id=external_artifact_id),
            **fields,
        )

    @classmethod
    def reset(cls, summary: str | None = None, **fields: Unpack[EventFields]) -> Self:
        """Start the context over; ``summary`` becomes the context later Events are checked against."""
        return cls(type="reset", **_given(content=summary), **fields)

    @classmethod
    def reference(cls, type: SelectorType, event_id: str, *, run_id: str | None = None) -> Self:
        """The latest stored Event with this ``event_id``, ``run_id`` and ``type``, used without a new check.

        An Event checked a moment ago may not be stored yet; the reference then comes back ``not_found``.
        """
        if type == "reset":  # runtime guard for untyped callers  # pyright: ignore[reportUnnecessaryComparison]
            raise ValueError("a reset Event cannot be a reference")
        return cls(type=type, event_id=event_id, **_given(run_id=run_id))


class EventsRateLimit(BaseModel):
    """Per-second Event limiter state from ``x-ratelimit-events-*`` response headers."""

    model_config = pydantic.ConfigDict(frozen=True, extra="allow", defer_build=True, populate_by_name=True)

    limit: int
    """Events the project may send per window."""
    remaining: int
    """Events left in the window, from the highest count any Event of this request saw."""
    reset: float
    """Seconds until the current window ends."""
    window: float
    """Window length in seconds."""


# Imported by resources/events.py and _exceptions.py.
def _parse_events_rate_limit(headers: httpx2.Headers) -> EventsRateLimit | None:  # pyright: ignore[reportUnusedFunction]
    raw_limit = headers.get("x-ratelimit-events-limit")
    raw_remaining = headers.get("x-ratelimit-events-remaining")
    raw_reset = headers.get("x-ratelimit-events-reset")
    raw_window = headers.get("x-ratelimit-events-window")
    if raw_limit is None or raw_remaining is None or raw_reset is None or raw_window is None:
        return None
    try:
        limit = int(raw_limit)
        remaining = int(raw_remaining)
        reset = float(raw_reset)
        window = float(raw_window)
    except ValueError:
        return None
    if limit < 0 or remaining < 0 or not math.isfinite(reset) or reset < 0 or not math.isfinite(window) or window <= 0:
        return None
    return EventsRateLimit(limit=limit, remaining=remaining, reset=reset, window=window)


class CheckedEvent(BaseModel):
    type: EventType | str
    status: EventStatus | str
    event_id: str
    internal_event_id: str | None = None


class EventCheckResult(PolicyResultsMixin, BaseModel):
    event: CheckedEvent
    run_id: str
    flagged: bool | None = None
    """``None`` when nothing was checked: a reference, a failure, a skip or no selected Policy (see ``note``)."""
    policies: PolicyResults | None = None
    note: str | None = None
    rate_limit: EventsRateLimit | None = None
    """Per-second Event limiter state from response headers, or ``None`` when absent."""


class EventResult(PolicyResultsMixin, BaseModel):
    type: EventType | str
    status: EventStatus | str
    event_id: str
    internal_event_id: str | None = None
    flagged: bool | None = None
    policies: PolicyResults | None = None
    note: str | None = None


class EventsCheckResult(BaseModel):
    """Results grouped by Event type, as the API returns them; ``results`` puts them in submission order."""

    flagged: bool = False
    run_id: str
    messages: list[EventResult] = []
    artifacts: list[EventResult] = []
    tools: list[EventResult] = []
    functions: list[EventResult] = []
    agents: list[EventResult] = []
    reasoning: list[EventResult] = []
    resets: list[EventResult] = []
    rate_limit: EventsRateLimit | None = None
    """Per-second Event limiter state from response headers, or ``None`` when absent."""

    _submitted_types: list[EventType] = pydantic.PrivateAttr(default_factory=list[EventType])

    @property
    def results(self) -> list[EventResult]:
        buckets: dict[EventType, list[EventResult]] = {
            "message": self.messages,
            "artifact": self.artifacts,
            "tool": self.tools,
            "function": self.functions,
            "agent": self.agents,
            "reasoning": self.reasoning,
            "reset": self.resets,
        }
        in_bucket_order = [result for bucket in buckets.values() for result in bucket]
        if len(self._submitted_types) != len(in_bucket_order):
            return in_bucket_order
        # Each bucket keeps submission order, so walking the submitted types restores the full order.
        cursors = {type: iter(bucket) for type, bucket in buckets.items()}
        ordered = [next(cursors[type], None) for type in self._submitted_types]
        return in_bucket_order if None in ordered else [result for result in ordered if result is not None]


class EventDetail(BaseModel):
    internal_event_id: str
    event_id: str
    type: EventType | str
    status: str
    run_id: str | None = None
    external_session_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class EventLookupResult(PolicyResultsMixin, BaseModel):
    event: EventDetail
    flagged: bool = False
    policies: PolicyResults = {}
    note: str | None = None
    metadata: Any = None
