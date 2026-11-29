from collections.abc import AsyncIterator, Iterator

from .._base_client import path_param
from .._resource import AsyncAPIResource, SyncAPIResource
from .._types import NotGiven, Timeout, not_given
from ..types.runs import RunGraph

__all__ = ["AsyncRuns", "Runs"]


def _graph_path(run_id: str) -> str:
    return f"/api/runs/{path_param(run_id)}/graph"


class Runs(SyncAPIResource):
    def get_graph(
        self,
        run_id: str,
        *,
        environment_id: str | None = None,
        limit: int | None = None,
        after: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> RunGraph:
        """One page of the run's graph: ``limit`` 1–100 Events (default 100), from the ``next_cursor`` in ``after``."""
        params = {"environment_id": self._client._environment(environment_id), "limit": limit, "after": after}
        return self._get(_graph_path(run_id), params=params, timeout=timeout, cast_to=RunGraph)

    def iter_graph(
        self,
        run_id: str,
        *,
        environment_id: str | None = None,
        limit: int | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Iterator[RunGraph]:
        """Every page of the run's graph; cursors do not snapshot a run that is still receiving Events.

        A page also carries the targets of its edges, so a node can appear on more than one page.
        """
        after: str | None = None
        while True:
            page = self.get_graph(run_id, environment_id=environment_id, limit=limit, after=after, timeout=timeout)
            yield page
            if not page.has_more or not page.next_cursor:
                return
            after = page.next_cursor


class AsyncRuns(AsyncAPIResource):
    async def get_graph(
        self,
        run_id: str,
        *,
        environment_id: str | None = None,
        limit: int | None = None,
        after: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> RunGraph:
        """One page of the run's graph: ``limit`` 1–100 Events (default 100), from the ``next_cursor`` in ``after``."""
        params = {"environment_id": self._client._environment(environment_id), "limit": limit, "after": after}
        return await self._get(_graph_path(run_id), params=params, timeout=timeout, cast_to=RunGraph)

    async def iter_graph(
        self,
        run_id: str,
        *,
        environment_id: str | None = None,
        limit: int | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> AsyncIterator[RunGraph]:
        """Every page of the run's graph; cursors do not snapshot a run that is still receiving Events.

        A page also carries the targets of its edges, so a node can appear on more than one page.
        """
        after: str | None = None
        while True:
            page = await self.get_graph(
                run_id, environment_id=environment_id, limit=limit, after=after, timeout=timeout
            )
            yield page
            if not page.has_more or not page.next_cursor:
                return
            after = page.next_cursor
