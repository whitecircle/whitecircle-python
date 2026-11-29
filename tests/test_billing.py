from datetime import date
from typing import Any

import pytest

from .conftest import Call, MockAPI

AMOUNT = {"count": 2, "cost_micros": 1500}
REPORT = {
    "from": "2026-05-01",
    "to": "2026-05-31",
    "message": AMOUNT,
    "artifact": {"image": AMOUNT, "video": AMOUNT, "website": AMOUNT},
    "tool": AMOUNT,
    "agent": AMOUNT,
    "function": AMOUNT,
    "reasoning": AMOUNT,
    "total_micros": 9000,
}


async def test_usage_by_period_and_by_range(call: Call, api: MockAPI) -> None:
    api.json(200, REPORT)
    api.json(200, REPORT)
    report = await call("billing", "usage", period=7)
    assert (api.last.method, api.last.url.raw_path) == ("GET", b"/api/usage?period=7")
    assert (report.from_, report.artifact.image.cost_micros, report.total_micros) == (date(2026, 5, 1), 1500, 9000)
    await call("billing", "usage", from_date=date(2026, 5, 1), to_date=date(2026, 5, 31))
    assert api.last.url.raw_path == b"/api/usage?from=2026-05-01&to=2026-05-31"


@pytest.mark.parametrize(
    "window",
    [
        {"from_date": date(2026, 5, 1)},
        {"period": 7, "from_date": date(2026, 5, 1), "to_date": date(2026, 5, 2)},
    ],
)
async def test_usage_rejects_mixed_windows(call: Call, api: MockAPI, window: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        await call("billing", "usage", **window)
    assert api.requests == []
