from functools import cached_property
from typing import TYPE_CHECKING

from ._base_client import AsyncAPIClient, SyncAPIClient

if TYPE_CHECKING:
    from .resources.artifacts import Artifacts, AsyncArtifacts
    from .resources.billing import AsyncBilling, Billing
    from .resources.conditions import AsyncConditions, Conditions
    from .resources.events import AsyncEvents, Events
    from .resources.policies import AsyncMetrics, AsyncPolicies, Metrics, Policies
    from .resources.runs import AsyncRuns, Runs
    from .resources.users import AsyncUsers, Users

__all__ = ["AsyncWhiteCircle", "WhiteCircle"]


class WhiteCircle(SyncAPIClient):
    """Client for the White Circle API.

    Reads ``WHITECIRCLE_API_KEY`` and ``WHITECIRCLE_ENVIRONMENT_ID`` when the arguments are left out.
    The host comes from ``base_url``, else ``region`` (``"eu"`` / ``"us"``), else ``WHITECIRCLE_BASE_URL``
    or ``WHITECIRCLE_REGION``, else the API key prefix (``wceu-`` is EU, ``wc-`` is US).
    """

    @cached_property
    def events(self) -> "Events":
        from .resources.events import Events

        return Events(self)

    @cached_property
    def runs(self) -> "Runs":
        from .resources.runs import Runs

        return Runs(self)

    @cached_property
    def artifacts(self) -> "Artifacts":
        from .resources.artifacts import Artifacts

        return Artifacts(self)

    @cached_property
    def policies(self) -> "Policies":
        from .resources.policies import Policies

        return Policies(self)

    @cached_property
    def metrics(self) -> "Metrics":
        from .resources.policies import Metrics

        return Metrics(self)

    @cached_property
    def conditions(self) -> "Conditions":
        from .resources.conditions import Conditions

        return Conditions(self)

    @cached_property
    def users(self) -> "Users":
        from .resources.users import Users

        return Users(self)

    @cached_property
    def billing(self) -> "Billing":
        from .resources.billing import Billing

        return Billing(self)


class AsyncWhiteCircle(AsyncAPIClient):
    @cached_property
    def events(self) -> "AsyncEvents":
        from .resources.events import AsyncEvents

        return AsyncEvents(self)

    @cached_property
    def runs(self) -> "AsyncRuns":
        from .resources.runs import AsyncRuns

        return AsyncRuns(self)

    @cached_property
    def artifacts(self) -> "AsyncArtifacts":
        from .resources.artifacts import AsyncArtifacts

        return AsyncArtifacts(self)

    @cached_property
    def policies(self) -> "AsyncPolicies":
        from .resources.policies import AsyncPolicies

        return AsyncPolicies(self)

    @cached_property
    def metrics(self) -> "AsyncMetrics":
        from .resources.policies import AsyncMetrics

        return AsyncMetrics(self)

    @cached_property
    def conditions(self) -> "AsyncConditions":
        from .resources.conditions import AsyncConditions

        return AsyncConditions(self)

    @cached_property
    def users(self) -> "AsyncUsers":
        from .resources.users import AsyncUsers

        return AsyncUsers(self)

    @cached_property
    def billing(self) -> "AsyncBilling":
        from .resources.billing import AsyncBilling

        return AsyncBilling(self)
