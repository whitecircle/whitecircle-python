from datetime import date

from pydantic import Field

from .._models import BaseModel

__all__ = ["ArtifactUsage", "UsageAmount", "UsageReport"]


class UsageAmount(BaseModel):
    count: int
    cost_micros: int
    """Millionths of one USD."""


class ArtifactUsage(BaseModel):
    image: UsageAmount
    video: UsageAmount
    """Counted, not billed."""
    website: UsageAmount
    """Counted, not billed."""


class UsageReport(BaseModel):
    """Usage and cost across every Environment for an inclusive day window."""

    from_: date = Field(alias="from")
    to: date
    message: UsageAmount
    artifact: ArtifactUsage
    tool: UsageAmount
    agent: UsageAmount
    function: UsageAmount
    reasoning: UsageAmount
    total_micros: int
    """Millionths of one USD."""
