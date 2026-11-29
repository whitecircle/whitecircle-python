from datetime import datetime
from typing import Any, Literal, TypeAlias

from .._models import BaseModel
from .shared import ViolationSource

__all__ = [
    "WebhookArtifact",
    "WebhookArtifactVerdict",
    "WebhookEvent",
    "WebhookEventType",
    "WebhookSession",
    "WebhookSessionVerdict",
    "WebhookStrikeAction",
    "WebhookStrikeActionUpdate",
]

WebhookEventType: TypeAlias = Literal[
    "session.violated",
    "review_manual.in_progress",
    "review_manual.completed",
    "review_auto.completed",
    "artifact.completed",
    "artifact.failed",
    "strike.action.updated",
    "strike.action.expired",
    "policy.created",
    "policy.updated",
    "policy.deleted",
    "environment.created",
    "environment.updated",
    "environment.deleted",
]


class WebhookSessionVerdict(BaseModel):
    violation: bool
    violation_source: list[ViolationSource | str]
    name: str | None = None


class WebhookSession(BaseModel):
    violation: bool
    internal_id: str
    external_id: str | None = None
    violations: dict[str, WebhookSessionVerdict]
    """Keyed by Policy id. Review events carry only the verdicts that changed."""


class WebhookArtifactVerdict(BaseModel):
    flagged: bool
    name: str


class WebhookArtifact(BaseModel):
    artifact_id: str
    violation: bool
    status: Literal["completed", "failed"] | str
    kind: str
    external_artifact_id: str | None = None
    internal_session_id: str | None = None
    policies: dict[str, WebhookArtifactVerdict]


class WebhookStrikeAction(BaseModel):
    id: str
    revision_id: str
    title: str
    points_threshold: int
    duration: int
    """Seconds; 0 means permanent."""
    expires_at: datetime | None = None


class WebhookStrikeActionUpdate(BaseModel):
    external_user_id: str
    """White Circle's internal id for the external user, not the `metadata.user.id` you sent."""
    total_points: int
    action: WebhookStrikeAction
    old_action: WebhookStrikeAction | None = None


class WebhookEvent(BaseModel):
    """Exactly the parts of the envelope that belong to `event_type` are set."""

    event_type: WebhookEventType | str
    session: WebhookSession | None = None
    artifact: WebhookArtifact | None = None
    strike_action_update: WebhookStrikeActionUpdate | None = None
    policy: dict[str, Any] | None = None
    old_policy: dict[str, Any] | None = None
    deployment: dict[str, Any] | None = None
    """The environment, under its wire name."""
    old_deployment: dict[str, Any] | None = None
