from datetime import date

from .._resource import AsyncAPIResource, SyncAPIResource
from .._types import NotGiven, Timeout, not_given
from ..types.billing import UsageReport

__all__ = ["AsyncBilling", "Billing"]


def _usage_params(period: int | None, from_date: date | None, to_date: date | None) -> dict[str, object]:
    if (from_date is None) != (to_date is None):
        raise ValueError("Pass from_date and to_date together.")
    if period is not None and from_date is not None:
        raise ValueError("Pass either period or from_date/to_date, not both.")
    return {"period": period, "from": from_date, "to": to_date}


class Billing(SyncAPIResource):
    def usage(
        self,
        *,
        period: int | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> UsageReport:
        """``period`` is trailing days (1-365, default 30); ``from_date`` to ``to_date`` is an inclusive range.

        Days are UTC: a ``to_date`` after today in UTC, such as ``date.today()`` just after midnight east of
        UTC, raises ``BadRequestError``.
        """
        return self._get(
            "/api/usage", params=_usage_params(period, from_date, to_date), timeout=timeout, cast_to=UsageReport
        )


class AsyncBilling(AsyncAPIResource):
    async def usage(
        self,
        *,
        period: int | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> UsageReport:
        """``period`` is trailing days (1-365, default 30); ``from_date`` to ``to_date`` is an inclusive range.

        Days are UTC: a ``to_date`` after today in UTC, such as ``date.today()`` just after midnight east of
        UTC, raises ``BadRequestError``.
        """
        return await self._get(
            "/api/usage", params=_usage_params(period, from_date, to_date), timeout=timeout, cast_to=UsageReport
        )
