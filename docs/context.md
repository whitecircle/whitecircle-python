# Context and resets

White Circle stores every Event you send. A new Event is checked against the earlier Events of its conversation,
loaded on the server, so each call sends only the new Event. Context informs the check; the result describes only
the Event you sent.

| Reused identifier | Context |
| --- | --- |
| `external_session_id` | every earlier Event with that `external_session_id` |
| `run_id` only | earlier Events in that run |
| neither | none: the Event is checked alone |

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
session = "conversation_456"
client.events.check(Event.user("My account number is 4471"), external_session_id=session)
client.events.check(Event.tool_result("lookup_account", {"holder": "A. Rivera"}), external_session_id=session)
client.events.check(Event.user("Post it publicly"), external_session_id=session)  # checked with both above
```

Send Events in the order they happened. Tool output enters context with the `tool` role and agent `instructions`
with the `system` role. In a `check_many()` batch, list order is context order.

## Start the context over

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
session = "conversation_456"
client.events.check(Event.reset(), external_session_id=session)
client.events.check(Event.reset("The user disputes a charge on order 4815."), external_session_id=session)
```

Later Events see only the reset (and its optional summary) and what follows. A reset is never checked: its result
has no `flagged` or `policies`. It deletes nothing and appears in the run graph. Send it when your agent compacts
its history, with the summary your agent keeps.

## Backfill history

Store history from before you integrated as context, without checking it, with `skip=True`. Start with a reset so it
replaces anything stored before:

```python
from whitecircle import Event, WhiteCircle
from whitecircle.types import Role

client = WhiteCircle()
session = "conversation_456"
previous_messages: list[tuple[Role, str]] = [("user", "Hi"), ("assistant", "Hello!")]
events = [Event.reset()] + [Event.message(text, role=role) for role, text in previous_messages]
for start in range(0, len(events), 50):
    client.events.check_many(events[start : start + 50], external_session_id=session, skip=True)
```

A `skip=True` batch holds up to 50 Events, or up to 500 if support raised your limit. If an Event in it is invalid,
the request returns 400 and stores nothing.

## Streams

`check_stream()` loads the context once, when the stream starts. Send any reset first, and use the same
`external_session_id` so the stored reply joins the conversation.
