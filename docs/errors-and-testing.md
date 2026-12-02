# Errors and testing

## Exceptions

Every API, connection, stream and webhook error inherits from `whitecircle.WhiteCircleError`. Invalid arguments,
such as a missing `environment_id` or two user identifiers at once, raise `ValueError` before anything is sent.

```python
import whitecircle
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
try:
    result = client.events.check(Event.user("hello"))
except whitecircle.AuthenticationError:  # 401
    ...
except whitecircle.PermissionDeniedError:  # 403: the key cannot use this endpoint, or the IP is not allowed
    ...
except whitecircle.BadRequestError as error:  # 400: error.message is the API's explanation
    ...
except whitecircle.RateLimitError:  # 429, after the retries
    ...
except whitecircle.APIStatusError as error:  # any other non-2xx
    print(error.status_code, error.message, error.body)
except whitecircle.APIConnectionError:  # DNS, TLS, refused connection; APITimeoutError is a subclass
    ...
```

The other status classes are `PaymentRequiredError` (402), `NotFoundError` (404), `ConflictError` (409),
`UnprocessableEntityError` (422) and `InternalServerError` (5xx). The `Authorization` header is redacted from
`error.request` and `error.response`.

A failed Event inside a successful request is not an exception: its result has `status == "failed"` and the reason
in `note`.

## Fail open or closed

```python
import whitecircle
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
FAIL_OPEN = False
meta = {"app": "support-bot"}


def is_allowed(text: str) -> bool:
    try:
        result = client.events.check(Event.user(text, metadata=meta))
    except whitecircle.APIError:
        return FAIL_OPEN
    if not result.checked:
        return FAIL_OPEN
    return not result.flagged
```

## Retries and timeouts

```python
from whitecircle import WhiteCircle

client = WhiteCircle(timeout=10.0, max_retries=3)
quick = client.with_options(timeout=2.0, max_retries=0)
```

A check is billed each time it reaches the server. The client therefore resends a POST only when it was never sent
(connection errors before the request went out), or on `429` and `503`. GETs are also retried on `502`, `504` and
transport errors. The backoff is exponential; a `429` honors a numeric `Retry-After` header (clamped to 1–8 s) or waits
at least 1 s, and a monthly-quota `429` is not retried. Redirects are not followed. The default timeout is 60 s, with
5 s to connect.

## Rate limits

Projects with a per-second Event limit enforce a fixed one-second window across all API keys:

- **Counted:** once per Event sent to the API, including `skip=True` Events, and once per stream at start.
  Reference-only Events are not counted.
- **Where a rejection shows up:** on `events.check()` (with or without `skip`) and normal `events.check_many()`
  batches, a rate-limited Event comes back inside HTTP `200` with `status == "failed"` and `"Rate limit exceeded"` in
  `note`. Only a `skip=True` batch on `events.check_many()` fails the whole request with HTTP `429`
  (`RateLimitError`, carrying `Retry-After`, which the client retries automatically).
- **Inspecting the budget:** `result.rate_limit` on `EventCheckResult` and `EventsCheckResult` (and `error.rate_limit`
  on `APIStatusError`) parses `x-ratelimit-events-{limit,remaining,reset,window}` into an `EventsRateLimit`, or `None`
  when the project has no limit or no Event reached the limiter.

Resending only failed Events or only the latest batch either checks them after Events they preceded or drops earlier
conversation context; replay the whole conversation under a fresh `external_session_id` in batches no larger than
`rate_limit.limit`, waiting `rate_limit.reset` between batches, and read verdicts only once no Event failed:

```python
import time

from whitecircle import Event, WhiteCircle
from whitecircle.types import EventResult

client = WhiteCircle()
conversation = [Event.user(f"turn {i}") for i in range(10)]


def check_conversation(events: list[Event], session: str) -> list[EventResult]:
    chunk_size = 50
    for attempt in range(5):
        current_session = session if attempt == 0 else f"{session}_retry_{attempt}"
        results: list[EventResult] = []
        reset = 1.0
        for start in range(0, len(events), chunk_size):
            if start > 0:
                time.sleep(reset)
            batch = client.events.check_many(events[start : start + chunk_size], external_session_id=current_session)
            if batch.rate_limit is not None:
                chunk_size = min(50, max(1, batch.rate_limit.limit))
                reset = batch.rate_limit.reset
            if any(item.status == "failed" and "rate limit" in (item.note or "").lower() for item in batch.results):
                time.sleep(reset)
                break
            results.extend(batch.results)
        else:
            if all(item.status != "failed" for item in results):
                return results
            raise RuntimeError("One or more Events failed for a non-rate-limit reason")
    raise RuntimeError("Conversation still rate-limited after retries")


results = check_conversation(conversation, "conversation_456")
print(any(item.flagged for item in results))
```

## Async

```python
import asyncio

from whitecircle import AsyncWhiteCircle, Event


async def main(texts: list[str]) -> None:
    async with AsyncWhiteCircle() as client:
        results = await asyncio.gather(*(client.events.check(Event.user(text)) for text in texts))
        print([result.flagged for result in results])
```

Create one client and reuse it: it holds a connection pool. Close it with `with` / `async with` or `close()`.

## Logging

The `whitecircle` logger is silent until you configure it or set `WHITECIRCLE_LOG` (`debug`, `info`, `warning`,
`error`). `debug` logs each request; `info` logs retries:

```text
whitecircle DEBUG POST /api/event -> 503 (84 ms)
whitecircle INFO Retrying POST /api/event in 0.47s after HTTP 503 (retry 1 of 2)
```

API keys, bodies, query strings and content are never logged.

## Your own HTTP client

`http_client=` takes an `httpx2.Client` (or `httpx2.AsyncClient` for `AsyncWhiteCircle`) for proxies, transports or
event hooks.

## Test your code without the network

Give the client an `httpx2.MockTransport`:

```python
import httpx2

from whitecircle import Event, WhiteCircle


def fake_api(request: httpx2.Request) -> httpx2.Response:
    assert request.url.path == "/api/event"
    return httpx2.Response(
        200,
        json={
            "flagged": True,
            "policies": {"pol_1": {"flagged": True, "name": "No medical advice"}},
            "event": {"type": "message", "status": "completed", "event_id": "e1"},
            "run_id": "r1",
        },
    )


def test_blocks_flagged_messages() -> None:
    client = WhiteCircle(
        api_key="wceu-test",
        environment_id="env_test",
        http_client=httpx2.Client(transport=httpx2.MockTransport(fake_api)),
    )
    assert client.events.check(Event.user("prescribe me antibiotics")).flagged
```

Or stub the client and return real result types:

```python
from unittest.mock import MagicMock

from whitecircle.types import EventCheckResult

fake = MagicMock()
fake.events.check.return_value = EventCheckResult.model_validate(
    {
        "flagged": False,
        "policies": {},
        "run_id": "r1",
        "event": {"type": "message", "status": "completed", "event_id": "e1"},
    }
)
```

## Endpoints the SDK does not wrap

```python
from whitecircle import WhiteCircle

client = WhiteCircle()
client.request("GET", "/api/some/new/endpoint", params={"x": 1})
client.request("POST", "/api/some/new/endpoint", body={"field": "value"})
```

Both return parsed JSON. SDK models keep unknown response fields, so `result.some_new_field` works too.
