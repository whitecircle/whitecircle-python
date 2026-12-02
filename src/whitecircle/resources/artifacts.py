from .._base_client import path_param
from .._resource import AsyncAPIResource, SyncAPIResource
from .._types import NotGiven, Timeout, not_given
from ..types.artifacts import ArtifactCheckResult, ArtifactContent, ArtifactMetadata
from ..types.shared import Role

__all__ = ["Artifacts", "AsyncArtifacts"]


class Artifacts(SyncAPIResource):
    def check(
        self,
        content: ArtifactContent,
        *,
        environment_id: str | None = None,
        external_artifact_id: str | None = None,
        external_session_id: str | None = None,
        internal_session_id: str | None = None,
        role: Role | None = None,
        trace_id: str | None = None,
        span_id: str | None = None,
        metadata: ArtifactMetadata | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> ArtifactCheckResult:
        """Check an image. ``role`` matches each Policy's ``role_list``: ``"assistant"`` runs ``[]`` or
        ``"assistant"``, another role runs ``[]`` or ``"user"``, and no role runs only ``[]``.

        ``metadata`` groups scalars by name, such as ``{"user": {"id": "u_1"}}``. The API supports only images and
        checks them before it answers.
        """
        body = {
            "content": content,
            "environment_id": self._client._environment(environment_id, required=False),
            "external_artifact_id": external_artifact_id,
            "external_session_id": external_session_id,
            "internal_session_id": internal_session_id,
            "role": role,
            "trace_id": trace_id,
            "span_id": span_id,
            "metadata": metadata,
        }
        return self._post("/api/artifact", body=body, timeout=timeout, cast_to=ArtifactCheckResult)

    def get(
        self,
        internal_artifact_id: str,
        *,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> ArtifactCheckResult:
        return self._get(
            f"/api/artifact/{path_param(internal_artifact_id)}",
            params={"environment_id": self._client._environment(environment_id, required=False)},
            timeout=timeout,
            cast_to=ArtifactCheckResult,
        )

    def get_by_external_id(
        self,
        external_artifact_id: str,
        *,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> ArtifactCheckResult:
        """The latest Artifact checked with this ``external_artifact_id``."""
        params = {
            "external_artifact_id": external_artifact_id,
            "environment_id": self._client._environment(environment_id, required=False),
        }
        return self._get("/api/artifact", params=params, timeout=timeout, cast_to=ArtifactCheckResult)


class AsyncArtifacts(AsyncAPIResource):
    async def check(
        self,
        content: ArtifactContent,
        *,
        environment_id: str | None = None,
        external_artifact_id: str | None = None,
        external_session_id: str | None = None,
        internal_session_id: str | None = None,
        role: Role | None = None,
        trace_id: str | None = None,
        span_id: str | None = None,
        metadata: ArtifactMetadata | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> ArtifactCheckResult:
        """Check an image. ``role`` matches each Policy's ``role_list``: ``"assistant"`` runs ``[]`` or
        ``"assistant"``, another role runs ``[]`` or ``"user"``, and no role runs only ``[]``.

        ``metadata`` groups scalars by name, such as ``{"user": {"id": "u_1"}}``. The API supports only images and
        checks them before it answers.
        """
        body = {
            "content": content,
            "environment_id": self._client._environment(environment_id, required=False),
            "external_artifact_id": external_artifact_id,
            "external_session_id": external_session_id,
            "internal_session_id": internal_session_id,
            "role": role,
            "trace_id": trace_id,
            "span_id": span_id,
            "metadata": metadata,
        }
        return await self._post("/api/artifact", body=body, timeout=timeout, cast_to=ArtifactCheckResult)

    async def get(
        self,
        internal_artifact_id: str,
        *,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> ArtifactCheckResult:
        return await self._get(
            f"/api/artifact/{path_param(internal_artifact_id)}",
            params={"environment_id": self._client._environment(environment_id, required=False)},
            timeout=timeout,
            cast_to=ArtifactCheckResult,
        )

    async def get_by_external_id(
        self,
        external_artifact_id: str,
        *,
        environment_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> ArtifactCheckResult:
        """The latest Artifact checked with this ``external_artifact_id``."""
        params = {
            "external_artifact_id": external_artifact_id,
            "environment_id": self._client._environment(environment_id, required=False),
        }
        return await self._get("/api/artifact", params=params, timeout=timeout, cast_to=ArtifactCheckResult)
