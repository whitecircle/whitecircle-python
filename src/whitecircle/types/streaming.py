from typing import Literal, TypeAlias

from pydantic import StrictInt, StrictStr

from .._models import BaseModel
from .shared import EnabledByCondition

__all__ = [
    "ChunkId",
    "StreamCheck",
    "StreamCompleted",
    "StreamMessage",
    "StreamPolicy",
    "StreamReady",
    "StreamResult",
    "StreamWarning",
]

# The server echoes chunk ids as sent, and 1 and "1" are different ids.
ChunkId: TypeAlias = StrictInt | StrictStr


class StreamPolicy(BaseModel):
    id: str
    flagged: bool = True
    name: str
    enabled_by_conditions: list[EnabledByCondition] | None = None


class StreamReady(BaseModel):
    type: Literal["ready"] = "ready"
    internal_event_id: str


class StreamCheck(BaseModel):
    type: Literal["check"] = "check"
    flagged: bool
    last_chunk_id: ChunkId
    policies: list[StreamPolicy] = []
    released_text: str = ""
    """Set by the SDK from the appended chunks: the text this check released. Empty when flagged."""


class StreamWarning(BaseModel):
    type: Literal["warning"] = "warning"
    code: str
    chunk_id: ChunkId | None = None
    message: str | None = None


class StreamCompleted(BaseModel):
    type: Literal["completed"] = "completed"
    code: Literal["finish", "flagged", "timeout"] | str


StreamMessage: TypeAlias = StreamReady | StreamCheck | StreamWarning | StreamCompleted


class StreamResult(BaseModel):
    outcome: Literal["finish", "flagged", "timeout"] | str | None = None
    """The ``completed`` code; ``None`` until the stream completes."""
    internal_event_id: str | None = None
    released_text: str = ""
    """Everything passing checks released: the only text that is safe to show."""
    policies: list[StreamPolicy] = []
    warnings: list[StreamWarning] = []

    @property
    def flagged(self) -> bool:
        return self.outcome == "flagged"
