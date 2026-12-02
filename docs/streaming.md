# Streaming replies

Send an assistant reply to White Circle as the model generates it and show only text that passed. Stream assistant
output only; check user messages and tool calls with `events.check()` under the same `external_session_id`.

## `check_stream`

```python
from whitecircle import WhiteCircle

client = WhiteCircle()
reply = client.events.check_stream(
    model_tokens(),  # any iterable of strings
    external_session_id="conversation_456",
    metadata={"user": {"region": "eu"}},
)
for text in reply:
    send_to_user(text)  # only released text

if reply.result.flagged:
    send_to_user("Sorry, I can't help with that.")
```

On the async client, `check_stream()` also takes an async iterable, and you iterate it with `async for`.

A stream runs only the Policies its Conditions select; the stream protocol takes no inline Policies.

When a batch is flagged the stream stops and `check_stream` closes your token iterator, so a generator that wraps
your model call stops generating. Text from the flagged batch is never released.

`reply.result` is filled in as the stream runs:

| Field | Meaning |
| --- | --- |
| `outcome` | `"finish"`, `"flagged"` or `"timeout"`; `None` until completed |
| `flagged` | `outcome == "flagged"` |
| `policies` | the Policies the flagged batch violated |
| `released_text` | all text released, the only text safe to show |
| `warnings` | chunks the server ignored; never shown |
| `internal_event_id` | the stored assistant `message` Event, for `client.events.get()` |

## From an OpenAI stream

```python
from collections.abc import Iterable, Iterator
from typing import Any

from whitecircle import WhiteCircle

client = WhiteCircle()


def openai_tokens(stream: Iterable[Any]) -> Iterator[str]:
    for chunk in stream:
        if chunk.choices and (delta := chunk.choices[0].delta.content):
            yield delta


stream = openai_client.chat.completions.create(
    model="gpt-4o-mini", messages=[{"role": "user", "content": "Hello"}], stream=True
)
for text in client.events.check_stream(openai_tokens(stream), external_session_id="conversation_456"):
    send_to_user(text)
```

## Errors

`check_stream` never retries and takes no `max_retries` argument. On `StreamError` or `StreamClosedError` the reply
was not fully checked: treat unreleased text as unsafe and, if you retry, send the whole reply in a new stream.

```python
from whitecircle import StreamClosedError, StreamError, WhiteCircle

client = WhiteCircle()
tokens = ["Hello, ", "world!"]
try:
    for text in client.events.check_stream(tokens, external_session_id="conversation_456"):
        send_to_user(text)
except StreamError as error:
    if error.retryable:  # capacity, server_shutdown, processing_failed, rate_limited
        ...
except StreamClosedError:
    ...  # closed without a verdict
```

Opening the stream raises the usual HTTP errors: `AuthenticationError` (401), `PermissionDeniedError` (403) and
`BadRequestError` (400).

- **Pauses:** a stream ends with `timeout` after 60 s without a chunk, so start it when the first token arrives if
  your model thinks or calls tools first.
- **Limits:** 256 KiB or 20,000 tokens of text and 10 minutes per stream. Appends over 15 KiB are split for you.
- **No matching Condition:** every batch passes; make sure a Condition matches the stream's `metadata`.

## Full control: `stream()`

```python
from whitecircle import WhiteCircle

client = WhiteCircle()
meta = {"user": {"region": "eu"}}
with client.events.stream(external_session_id="conversation_456", metadata=meta) as stream:
    for token in model_tokens():
        stream.append(token)
        while (message := stream.receive(timeout=0)) is not None:  # what has arrived, without blocking
            if message.type == "check" and not message.flagged:
                send_to_user(message.released_text)
        if stream.done:
            break
    stream.finish()
    for message in stream:  # blocks until completed, or raises StreamError / StreamClosedError
        if message.type == "check" and not message.flagged:
            send_to_user(message.released_text)

print(stream.result.outcome, stream.result.internal_event_id)
```

Entering the `with` block opens the WebSocket and waits for `ready`. The async stream is the same with
`async with`, `await stream.append(...)`, `await stream.receive(...)`, `await stream.finish()` and
`async for message in stream`.
