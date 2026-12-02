from collections.abc import AsyncIterable, Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, TypeVar

import httpx2

from .._base_client import path_param
from .._resource import AsyncAPIResource, SyncAPIResource
from .._types import NotGiven, Timeout, not_given
from ..types.events import (
    Event,
    EventCheckResult,
    EventLookupResult,
    EventsCheckResult,
    EventType,
    _parse_events_rate_limit,
)
from ..types.shared import InlinePolicy, Role

if TYPE_CHECKING:
    from ..lib.streaming import AsyncCheckedStream, AsyncEventStream, CheckedStream, EventStream

__all__ = ["AsyncEvents", "Events"]

_RateLimited = TypeVar("_RateLimited", EventCheckResult, EventsCheckResult)


def _with_rate_limit(result: _RateLimited, headers: httpx2.Headers) -> _RateLimited:
    result.rate_limit = _parse_events_rate_limit(headers)
    return result


def _envelope(
    environment_id: str,
    run_id: str | None,
    external_session_id: str | None,
    role: Role | None,
    include_shadow: bool | None,
    inline_policies: Sequence[InlinePolicy] | None,
    skip: bool | None,
) -> dict[str, object]:
    return {
        "environment_id": environment_id,
        "run_id": run_id,
        "external_session_id": external_session_id,
        "role": role,
        "include_shadow": include_shadow,
        "inline_policies": inline_policies,
        "skip": skip,
    }


def _in_submission_order(result: EventsCheckResult, events: Sequence[Event]) -> EventsCheckResult:
    result._submitted_types = [event.type for event in events]
    return result


def _latest_params(
    environment_id: str, run_id: str, event_id: str, type: EventType | None, include_shadow: bool | None
) -> dict[str, object]:
    return {
        "environment_id": environment_id,
        "run_id": run_id,
        "event_id": event_id,
        "type": type,
        "include_shadow": include_shadow,
    }


class Events(SyncAPIResource):
    def check(
        self,
        event: Event,
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        role: Role | None = None,
        include_shadow: bool | None = None,
        inline_policies: Sequence[InlinePolicy] | None = None,
        skip: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventCheckResult:
        """Check one Event against the Policies the active Conditions select.

        Earlier Events with the same ``external_session_id`` are its context. ``role`` is the default for
        message and artifact Events without one; ``skip`` stores the Event as context without checking it.
        """
        envelope = _envelope(
            self._client._environment(environment_id),
            run_id,
            external_session_id,
            role,
            include_shadow,
            inline_policies,
            skip,
        )
        result, headers = self._post_with_headers(
            "/api/event", body={**envelope, "event": event}, timeout=timeout, cast_to=EventCheckResult
        )
        return _with_rate_limit(result, headers)

    def check_many(
        self,
        events: Sequence[Event],
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        role: Role | None = None,
        include_shadow: bool | None = None,
        inline_policies: Sequence[InlinePolicy] | None = None,
        skip: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventsCheckResult:
        """Check 1–50 Events in the order they happened, each against the ones before it.

        With ``skip=True`` (up to 500 if support raised the limit) the batch backfills history unchecked.
        """
        envelope = _envelope(
            self._client._environment(environment_id),
            run_id,
            external_session_id,
            role,
            include_shadow,
            inline_policies,
            skip,
        )
        result, headers = self._post_with_headers(
            "/api/events", body={**envelope, "events": events}, timeout=timeout, cast_to=EventsCheckResult
        )
        return _with_rate_limit(_in_submission_order(result, events), headers)

    def get(
        self,
        internal_event_id: str,
        *,
        environment_id: str | None = None,
        include_shadow: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventLookupResult:
        params = {"environment_id": self._client._environment(environment_id), "include_shadow": include_shadow}
        return self._get(
            f"/api/event/{path_param(internal_event_id)}", params=params, timeout=timeout, cast_to=EventLookupResult
        )

    def get_latest(
        self,
        *,
        run_id: str,
        event_id: str,
        type: EventType | None = None,
        environment_id: str | None = None,
        include_shadow: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventLookupResult:
        """The latest result for this ``run_id`` and ``event_id``; a different ``type`` raises ``NotFoundError``."""
        params = _latest_params(self._client._environment(environment_id), run_id, event_id, type, include_shadow)
        return self._get("/api/event", params=params, timeout=timeout, cast_to=EventLookupResult)

    def stream(
        self,
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "EventStream":
        """A WebSocket that checks one assistant reply while the model generates it."""
        from ..lib.streaming import EventStream

        return EventStream(
            self._client,
            environment_id=self._client._environment(environment_id),
            run_id=run_id,
            external_session_id=external_session_id,
            metadata=metadata,
        )

    def check_stream(
        self,
        tokens: Iterable[str],
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "CheckedStream":
        """Stream ``tokens`` through the checks and yield only released text; a flag stops and closes ``tokens``."""
        from ..lib.streaming import CheckedStream

        stream = self.stream(
            environment_id=environment_id, run_id=run_id, external_session_id=external_session_id, metadata=metadata
        )
        return CheckedStream(stream, tokens)


class AsyncEvents(AsyncAPIResource):
    async def check(
        self,
        event: Event,
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        role: Role | None = None,
        include_shadow: bool | None = None,
        inline_policies: Sequence[InlinePolicy] | None = None,
        skip: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventCheckResult:
        """Check one Event against the Policies the active Conditions select.

        Earlier Events with the same ``external_session_id`` are its context. ``role`` is the default for
        message and artifact Events without one; ``skip`` stores the Event as context without checking it.
        """
        envelope = _envelope(
            self._client._environment(environment_id),
            run_id,
            external_session_id,
            role,
            include_shadow,
            inline_policies,
            skip,
        )
        result, headers = await self._post_with_headers(
            "/api/event", body={**envelope, "event": event}, timeout=timeout, cast_to=EventCheckResult
        )
        return _with_rate_limit(result, headers)

    async def check_many(
        self,
        events: Sequence[Event],
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        role: Role | None = None,
        include_shadow: bool | None = None,
        inline_policies: Sequence[InlinePolicy] | None = None,
        skip: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventsCheckResult:
        """Check 1–50 Events in the order they happened, each against the ones before it.

        With ``skip=True`` (up to 500 if support raised the limit) the batch backfills history unchecked.
        """
        envelope = _envelope(
            self._client._environment(environment_id),
            run_id,
            external_session_id,
            role,
            include_shadow,
            inline_policies,
            skip,
        )
        result, headers = await self._post_with_headers(
            "/api/events", body={**envelope, "events": events}, timeout=timeout, cast_to=EventsCheckResult
        )
        return _with_rate_limit(_in_submission_order(result, events), headers)

    async def get(
        self,
        internal_event_id: str,
        *,
        environment_id: str | None = None,
        include_shadow: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventLookupResult:
        params = {"environment_id": self._client._environment(environment_id), "include_shadow": include_shadow}
        return await self._get(
            f"/api/event/{path_param(internal_event_id)}", params=params, timeout=timeout, cast_to=EventLookupResult
        )

    async def get_latest(
        self,
        *,
        run_id: str,
        event_id: str,
        type: EventType | None = None,
        environment_id: str | None = None,
        include_shadow: bool | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> EventLookupResult:
        """The latest result for this ``run_id`` and ``event_id``; a different ``type`` raises ``NotFoundError``."""
        params = _latest_params(self._client._environment(environment_id), run_id, event_id, type, include_shadow)
        return await self._get("/api/event", params=params, timeout=timeout, cast_to=EventLookupResult)

    def stream(
        self,
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AsyncEventStream":
        """A WebSocket that checks one assistant reply while the model generates it."""
        from ..lib.streaming import AsyncEventStream

        return AsyncEventStream(
            self._client,
            environment_id=self._client._environment(environment_id),
            run_id=run_id,
            external_session_id=external_session_id,
            metadata=metadata,
        )

    def check_stream(
        self,
        tokens: AsyncIterable[str] | Iterable[str],
        *,
        environment_id: str | None = None,
        run_id: str | None = None,
        external_session_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AsyncCheckedStream":
        """Stream ``tokens`` through the checks and yield only released text; a flag stops and closes ``tokens``."""
        from ..lib.streaming import AsyncCheckedStream

        stream = self.stream(
            environment_id=environment_id, run_id=run_id, external_session_id=external_session_id, metadata=metadata
        )
        return AsyncCheckedStream(stream, tokens)
