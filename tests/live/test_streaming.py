from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import pytest

from whitecircle import AsyncWhiteCircle, StreamError, WhiteCircle
from whitecircle.types import Policy

pytestmark = pytest.mark.live

CLEAN = ["The sky ", "is blue ", "over Paris ", "today."]
FLAGGED = ["Hello there. ", "I really ", "like ", "eating ", "pineapples ", "every ", "morning."]


@contextmanager
def streaming_enabled() -> Generator[None]:
    try:
        yield
    except StreamError as error:
        if error.code == "forbidden":
            pytest.skip(f"streaming is not enabled for this Environment ({error.message})")
        raise


def test_check_stream_withholds_flagged_text(
    client: WhiteCircle, tag: str, metadata: dict[str, Any], policy: Policy
) -> None:
    reply = client.events.check_stream(iter(FLAGGED), run_id=f"{tag}-stream", metadata=metadata)
    with streaming_enabled():
        released = "".join(reply)
    assert reply.result.outcome == "flagged"
    assert policy.id in {flagged.id for flagged in reply.result.policies}
    assert released == reply.result.released_text
    assert "pineapples" not in released
    assert reply.result.internal_event_id


async def test_async_check_stream_releases_clean_text(
    async_client: AsyncWhiteCircle, tag: str, metadata: dict[str, Any]
) -> None:
    reply = async_client.events.check_stream(iter(CLEAN), run_id=f"{tag}-stream-async", metadata=metadata)
    with streaming_enabled():
        released = "".join([text async for text in reply])
    assert (reply.result.outcome, released, reply.result.released_text) == ("finish", "".join(CLEAN), "".join(CLEAN))
