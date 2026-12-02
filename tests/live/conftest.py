import os
import secrets
import struct
import time
import zlib
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import datetime, timedelta
from typing import Any, TypeVar, cast

import pydantic
import pytest

from whitecircle import AsyncWhiteCircle, NotFoundError, Rule, WhiteCircle, field
from whitecircle.types import Condition, Policy

# Read at import, before the root conftest's autouse fixture strips WHITECIRCLE_* from each test.
LIVE_ENV = {name: value for name, value in os.environ.items() if name.startswith("WHITECIRCLE_")}

_T = TypeVar("_T")


@pytest.fixture(autouse=True)
def without_ambient_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    if not LIVE_ENV.get("WHITECIRCLE_API_KEY"):
        pytest.skip("live tests need WHITECIRCLE_API_KEY")
    for name, value in LIVE_ENV.items():
        monkeypatch.setenv(name, value)


@pytest.fixture(autouse=True)
def sleeps() -> list[float]:
    """Retries really wait here: the API rate-limits."""
    return []


@pytest.fixture(scope="session")
def environment_id() -> str:
    return LIVE_ENV.get("WHITECIRCLE_ENVIRONMENT_ID") or pytest.skip("live tests need WHITECIRCLE_ENVIRONMENT_ID")


@pytest.fixture(scope="session")
def live_client() -> Iterator[WhiteCircle]:
    if not LIVE_ENV.get("WHITECIRCLE_API_KEY"):
        pytest.skip("live tests need WHITECIRCLE_API_KEY")
    with WhiteCircle(
        api_key=LIVE_ENV["WHITECIRCLE_API_KEY"], environment_id=LIVE_ENV.get("WHITECIRCLE_ENVIRONMENT_ID")
    ) as client:
        yield client


@pytest.fixture
def client(live_client: WhiteCircle) -> WhiteCircle:
    return live_client


@pytest.fixture
async def async_client() -> AsyncIterator[AsyncWhiteCircle]:
    async with AsyncWhiteCircle() as client:
        yield client


@pytest.fixture(scope="session")
def tag() -> str:
    """Prefix for everything a run creates; the suite never changes objects without it."""
    return f"sdk-live-{secrets.token_hex(4)}"


@pytest.fixture
def created(live_client: WhiteCircle) -> Iterator[list[tuple[str, str]]]:
    """``(resource, id)`` pairs a test made; whatever it left active is deleted afterwards."""
    made: list[tuple[str, str]] = []
    yield made
    for resource, id in made:
        api = getattr(live_client, resource)
        if api.get(id).state.lower() != "inactive":
            api.delete(id)


@pytest.fixture(scope="session")
def policy(live_client: WhiteCircle, tag: str) -> Iterator[Policy]:
    created = live_client.policies.create(name=f"{tag}-pineapples", rules=[Rule.flag("Any mention of pineapples")])
    yield created
    live_client.policies.delete(created.id)


@pytest.fixture(scope="session")
def condition(live_client: WhiteCircle, tag: str, environment_id: str, policy: Policy) -> Iterator[Condition]:
    """Selects ``policy`` only for Events whose metadata carries this run's tag."""
    created = live_client.conditions.create(
        name=f"{tag}-selector",
        conditions=field("sdk_live") == tag,
        environment_ids=[environment_id],
        policy_ids=[policy.id],
        state="Active",
    )
    yield created
    live_client.conditions.delete(created.id)


@pytest.fixture(scope="session")
def metadata(tag: str, condition: Condition) -> dict[str, Any]:
    """Event metadata the session's Condition matches, so Events carrying it are checked against ``policy``."""
    return {"sdk_live": tag, "user": {"id": f"{tag}-user"}}


_IGNORED_EXTRA: dict[type[pydantic.BaseModel], frozenset[str]] = {
    # The API still returns applies_to and content_type on Policy payloads, which the SDK intentionally omits.
    Policy: frozenset({"applies_to", "content_type"}),
}


def assert_known_fields(value: object, path: str = "") -> None:
    """Fail on response fields the SDK model does not declare (extra="allow" would hide them) and naive datetimes."""
    if isinstance(value, pydantic.BaseModel):
        extra = set(value.model_extra or ()) - _IGNORED_EXTRA.get(type(value), frozenset())
        assert not extra, f"undeclared fields at {path or type(value).__name__}: {sorted(extra)}"
        for name in type(value).model_fields:
            assert_known_fields(getattr(value, name), f"{path}.{name}" if path else name)
    elif isinstance(value, datetime):
        assert value.tzinfo is not None, f"naive datetime at {path}"
    elif isinstance(value, list | tuple):
        for index, item in enumerate(cast(list[object], value)):
            assert_known_fields(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in cast(dict[object, object], value).items():
            assert_known_fields(item, f"{path}[{key!r}]")


def assert_same_stored(read: pydantic.BaseModel, written: pydantic.BaseModel) -> None:
    """Writes answer with microsecond timestamps; reads return them as stored, rounded to the millisecond."""
    times = {name for name, value in written if isinstance(value, datetime)}
    assert read.model_dump(exclude=times) == written.model_dump(exclude=times)
    for name in times:
        assert abs(getattr(read, name) - getattr(written, name)) <= timedelta(microseconds=500)


def png(rgb: tuple[int, int, int] = (200, 30, 30), size: int = 64) -> bytes:
    """A solid-colour PNG, so the suite ships no binary fixtures."""
    rows = b"".join(b"\x00" + bytes(rgb) * size for _ in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def eventually(read: Callable[[], _T], *, ready: Callable[[_T], bool] | None = None, seconds: float = 30) -> _T:
    """Results are stored a few seconds after a check: retry 404s, and values ``ready`` rejects.

    After ``seconds`` the last value is returned anyway, so the caller's assertions report it.
    """
    deadline = time.monotonic() + seconds
    while True:
        try:
            value = read()
        except NotFoundError:
            if time.monotonic() > deadline:
                raise
        else:
            if ready is None or ready(value) or time.monotonic() > deadline:
                return value
        time.sleep(1)
