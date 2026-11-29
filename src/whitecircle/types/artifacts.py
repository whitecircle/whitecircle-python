import base64
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal, Self, TypeAlias

from .._models import BaseModel
from .shared import PolicyResults, PolicyResultsMixin, _given

__all__ = ["ArtifactCheckResult", "ArtifactContent", "ArtifactMetadata", "ArtifactStatus"]

ArtifactStatus: TypeAlias = Literal["completed", "processing", "failed"]
# The artifact route rejects any other shape, unlike free-form Event metadata.
ArtifactMetadata: TypeAlias = Mapping[str, Mapping[str, str | int | float | bool]]


class ArtifactContent(BaseModel):
    """An image to check: JPEG, PNG, WebP, GIF, SVG, BMP, ICO or HEIC, up to 20 MB.

    The format is detected from the bytes, so ``mime_type`` is optional.
    """

    kind: Literal["image"] = "image"
    """The API supports only images: no video or website kinds."""
    mime_type: str | None = None
    url: str | None = None
    data: str | None = None
    name: str | None = None

    def model_post_init(self, context: Any, /) -> None:
        # The server requires kind, and request bodies leave unset defaults out.
        self.model_fields_set.add("kind")

    @classmethod
    def from_url(cls, url: str, *, mime_type: str | None = None, name: str | None = None) -> Self:
        """An image White Circle downloads itself (5 s timeout, up to 5 redirects)."""
        return cls(url=url, **_given(mime_type=mime_type, name=name))

    @classmethod
    def from_bytes(cls, data: bytes, *, mime_type: str | None = None, name: str | None = None) -> Self:
        encoded = base64.b64encode(data).decode("ascii")
        return cls(data=encoded, **_given(mime_type=mime_type, name=name))


class ArtifactCheckResult(PolicyResultsMixin, BaseModel):
    status: ArtifactStatus | str
    kind: str
    internal_artifact_id: str
    policies: PolicyResults = {}
    flagged: bool | None = None
    """``None`` while ``processing`` (HTTP 202) or when ``failed``; see ``note``."""
    external_artifact_id: str | None = None
    internal_session_id: str | None = None
    external_session_id: str | None = None
    note: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
