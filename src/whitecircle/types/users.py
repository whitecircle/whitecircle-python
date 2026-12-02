from datetime import datetime
from typing import Literal, TypeAlias

from .._models import BaseModel

__all__ = [
    "Appeal",
    "AppealCreateResult",
    "AppealStatus",
    "Strike",
    "StrikeAppealInfo",
    "StrikeCreateResult",
    "StrikePolicy",
    "UserProperties",
    "UserPropertiesUpdateResult",
    "UserPropertyValue",
    "UserRisk",
]

AppealStatus: TypeAlias = Literal["created", "in_review", "closed"]
UserPropertyValue: TypeAlias = str | int | float | bool | None


class StrikePolicy(BaseModel):
    id: str
    name: str
    severity: str
    """The Policy's severity level title, lowercased (``"high"``)."""


class StrikeAppealInfo(BaseModel):
    time: int
    status: str


class Strike(BaseModel):
    points: int
    created_at: datetime
    expires_at: datetime | None = None
    """``None`` for a strike that never expires."""
    reason: Literal["violated_policy", "manual"] | str
    internal_session_id: str
    """Pass this as ``session_id`` to appeal the strike; strikes have no public ID."""
    external_session_id: str | None = None
    appeal: StrikeAppealInfo | None = None
    policy: StrikePolicy


class UserRisk(BaseModel):
    total_strike_points: int = 0
    """All active strikes. The action threshold counts only the highest strike per session, so it can be lower."""
    strikes: list[Strike] = []
    """Active strikes only."""
    action: str | None = None
    """Title of the effective action as configured for the team (``"Suspend"``), or ``None``."""
    action_expires_at: datetime | None = None
    """``None`` while an action is permanent, and when there is no action."""


class StrikeCreateResult(BaseModel):
    strike: Strike
    action: str | None = None
    action_expires_at: datetime | None = None


class AppealCreateResult(BaseModel):
    appeal_id: str
    status: AppealStatus | str


class Appeal(BaseModel):
    appeal_id: str
    status: AppealStatus | str
    current_level: str | None = None
    """The strike's severity level (``"high"``), not the action; ``None`` once the strike is canceled."""
    current_points: int
    """``0`` once the strike is canceled."""
    updated_by: str | None = None


class UserProperties(BaseModel):
    user_id: str
    """The user's external ID, else their normalized email, else their IP."""
    properties: dict[str, UserPropertyValue]
    """On update, keys merge into the stored properties and ``None`` removes a key."""


class UserPropertiesUpdateResult(BaseModel):
    users: list[UserProperties]
    """The merged properties of each updated user, in request order."""
    not_found: list[str]
    """User IDs that don't exist; nothing was written for them."""
