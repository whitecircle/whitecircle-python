from datetime import UTC, datetime, timedelta

import pytest

from whitecircle import BadRequestError, WhiteCircle

from ..conftest import Call
from .conftest import assert_known_fields

pytestmark = pytest.mark.live


async def test_usage_for_trailing_days(call: Call) -> None:
    report = await call("billing", "usage", period=7)
    assert_known_fields(report)
    assert (report.to - report.from_).days == 6
    assert report.total_micros >= 0


def test_usage_window_is_in_utc_days(client: WhiteCircle) -> None:
    today = datetime.now(UTC).date()
    report = client.billing.usage(from_date=today - timedelta(days=2), to_date=today)
    assert (report.from_, report.to) == (today - timedelta(days=2), today)
    with pytest.raises(BadRequestError, match="future"):
        client.billing.usage(from_date=today, to_date=today + timedelta(days=1))
