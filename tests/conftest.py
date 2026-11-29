import json
import os
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from operator import attrgetter
from typing import Any

import httpx2
import pytest

from whitecircle import AsyncWhiteCircle, WhiteCircle, _base_client

API_KEY = "wceu-test-key"
ENVIRONMENT_ID = "env_test"
BASE_URL = "https://eu.whitecircle.com"

Reply = httpx2.Response | Exception | Callable[[httpx2.Request], httpx2.Response]


class MockAPI:
    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self._replies: list[Reply] = []

    def reply(self, *replies: Reply) -> None:
        self._replies.extend(replies)

    def json(self, status: int = 200, body: Any = None, **kwargs: Any) -> None:
        self.reply(httpx2.Response(status, json=body, **kwargs))

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if not self._replies:
            raise AssertionError(f"unexpected request: {request.method} {request.url.path}")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx2.Response):
            return reply
        return reply(request)

    @property
    def last(self) -> httpx2.Request:
        return self.requests[-1]

    def last_json(self) -> Any:
        return json.loads(self.last.content)


@pytest.fixture(autouse=True)
def without_ambient_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith("WHITECIRCLE_"):
            monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Retry delays the client asked for, without waiting for them."""
    delays: list[float] = []

    async def async_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(_base_client, "_sleep", delays.append)
    monkeypatch.setattr(_base_client, "_async_sleep", async_sleep)
    return delays


@pytest.fixture
def api() -> MockAPI:
    return MockAPI()


@pytest.fixture
def client(api: MockAPI) -> Iterator[WhiteCircle]:
    with httpx2.Client(transport=httpx2.MockTransport(api.handler)) as http_client:
        yield WhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)


@pytest.fixture
async def async_client(api: MockAPI) -> AsyncIterator[AsyncWhiteCircle]:
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(api.handler)) as http_client:
        yield AsyncWhiteCircle(api_key=API_KEY, environment_id=ENVIRONMENT_ID, http_client=http_client)


Call = Callable[..., Awaitable[Any]]


@pytest.fixture(params=["sync", "async"])
def call(request: pytest.FixtureRequest, client: WhiteCircle, async_client: AsyncWhiteCircle) -> Call:
    """Run ``client.<resource>.<method>(...)`` on the sync or the async client; ``resource`` may be dotted."""

    async def run(resource: str, method: str, *args: Any, **kwargs: Any) -> Any:
        if request.param == "sync":
            return attrgetter(f"{resource}.{method}")(client)(*args, **kwargs)
        return await attrgetter(f"{resource}.{method}")(async_client)(*args, **kwargs)

    return run
