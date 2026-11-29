from datetime import datetime
from typing import Literal, TypeAlias

from .._models import BaseModel

__all__ = ["EdgeKind", "GraphEdge", "GraphNode", "GraphNodeRef", "RunGraph"]

EdgeKind: TypeAlias = Literal["parent", "link"]


class GraphNodeRef(BaseModel):
    run_id: str
    event_id: str


class GraphNode(GraphNodeRef):
    """The latest attempt of one ``event_id``; ``internal_event_id`` is ``None`` for a target not stored yet."""

    environment_id: str | None = None
    type: str
    internal_event_id: str | None = None
    name: str | None = None
    content_field: str | None = None
    call_id: str | None = None
    stream_id: str | None = None
    sequence: int | None = None
    role: str | None = None
    status: str | None = None
    violation: bool | None = None
    effective_violation: bool | None = None
    not_sure: bool | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    external_session_id: str | None = None


class GraphEdge(BaseModel):
    """``parent`` edges build the run tree; ``link`` edges are causal inputs and may cross runs."""

    kind: EdgeKind | str
    source: GraphNodeRef
    target: GraphNodeRef


class RunGraph(BaseModel):
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    next_cursor: str | None = None
    has_more: bool = False
