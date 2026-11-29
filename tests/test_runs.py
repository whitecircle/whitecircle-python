from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

from whitecircle import AsyncWhiteCircle, WhiteCircle

from .conftest import API_KEY, Call, MockAPI

NODE = {
    "run_id": "run 1",
    "event_id": "evt_1",
    "type": "message",
    "internal_event_id": "int_1",
    "created_at": "2026-06-01T14:00:00.250+02:00",
}
EDGE = {
    "kind": "parent",
    "source": {"run_id": "run 1", "event_id": "evt_1"},
    "target": {"run_id": "run 1", "event_id": "evt_2"},
}


def page(cursor: str | None) -> dict[str, Any]:
    return {"nodes": [NODE], "edges": [EDGE], "next_cursor": cursor, "has_more": cursor is not None}


async def test_get_graph_query(call: Call, api: MockAPI) -> None:
    api.json(200, page(None))
    graph = await call("runs", "get_graph", "run 1", limit=10, after="cur_1")
    assert api.last.method == "GET"
    assert api.last.url.raw_path == b"/api/runs/run%201/graph?environment_id=env_test&limit=10&after=cur_1"
    assert graph.edges[0].target.event_id == "evt_2"
    assert graph.nodes[0].created_at == datetime(2026, 6, 1, 12, 0, 0, 250000, tzinfo=UTC)
    assert not graph.has_more


def test_iter_graph_follows_cursor(client: WhiteCircle, api: MockAPI) -> None:
    api.json(200, page("cur_1"))
    api.json(200, page(None))
    pages = list(client.runs.iter_graph("run_1", limit=1))
    assert len(pages) == 2
    assert [dict(request.url.params) for request in api.requests] == [
        {"environment_id": "env_test", "limit": "1"},
        {"environment_id": "env_test", "limit": "1", "after": "cur_1"},
    ]


async def test_async_iter_graph_follows_cursor(async_client: AsyncWhiteCircle, api: MockAPI) -> None:
    api.json(200, page("cur_1"))
    api.json(200, page(None))
    pages = [graph async for graph in async_client.runs.iter_graph("run_1", environment_id="env_call")]
    assert len(pages) == 2
    assert [dict(request.url.params) for request in api.requests] == [
        {"environment_id": "env_call"},
        {"environment_id": "env_call", "after": "cur_1"},
    ]


async def test_get_graph_requires_an_environment() -> None:
    transport = httpx2.MockTransport(lambda request: pytest.fail(f"sent {request.url}"))
    with (
        httpx2.Client(transport=transport) as http_client,
        pytest.raises(ValueError, match="environment_id"),
    ):
        WhiteCircle(api_key=API_KEY, http_client=http_client).runs.get_graph("run_1")
    async with httpx2.AsyncClient(transport=transport) as async_http_client:
        with pytest.raises(ValueError, match="environment_id"):
            await AsyncWhiteCircle(api_key=API_KEY, http_client=async_http_client).runs.get_graph("run_1")
