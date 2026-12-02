# Metadata and Conditions

A dashboard Policy runs on an Event only when an active Condition on the Event's Environment matches the Event's
`metadata`. Inline Policies always run. No match means no Policies and no verdict.

## Put metadata on every Event

`metadata` is any JSON object (up to 256 KiB) and goes on each Event; it does not carry over to the next one.

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
meta = {"app": "support-bot", "user": {"id": "user-123", "region": "eu", "plan": "pro", "age": 34}}
session = "conversation_456"

client.events.check(Event.user("Can you refund my order?", metadata=meta), external_session_id=session)
client.events.check(
    Event.tool_call("lookup_order", {"order_id": "4815"}, call_id="c1", metadata=meta), external_session_id=session
)
```

Streams take one `metadata` for the whole reply: `client.events.check_stream(tokens, metadata=meta)`.
`client.artifacts.check()` stores its `metadata`, but picks Policies by `role`; to route an image through
Conditions, send it as `Event.image()` (see [Images](images.md)). Its `metadata` is stricter, as its type
`ArtifactMetadata` says: groups of strings, numbers or booleans, such as `{"user": {"id": "user-123"}}`. The API
answers a top-level value such as `{"app": "support-bot"}` with `BadRequestError`.

`user.id`, `user.email` and `user.ip` also connect violations to a user for the [strike
system](strikes-and-webhooks.md).

## Match it with a Condition

```python
from whitecircle import WhiteCircle, field

client = WhiteCircle()
condition = client.conditions.create(
    name="EU pro users",
    conditions=(field("user.region") == "eu") & (field("user.plan") == "pro"),
    environment_ids=["env_prod"],
    policy_ids=["pol_123"],
    state="Active",
)
```

Fields are dot paths into `metadata`. All comparisons must match; there is no "or", so create one Condition per
alternative. Leave `conditions` out to match every Event in the Environments. A plain dict in the API's shape works
too.

| Python | Operator |
| --- | --- |
| `==`, `!=` | `eq`, `neq` |
| `>`, `>=`, `<`, `<=` | `gt`, `gte`, `lt`, `lte` |
| `.is_in([...])`, `.not_in([...])` | `in`, `not_in` |
| `.contains(x)` | `contains`: substring, list item or object key |
| `.starts_with(s)`, `.ends_with(s)` | `starts_with`, `ends_with` |
| `.exists()`, `.not_exists()` | `exists`, `not_exists` |
| `.regex(p)` | `regex` (Rust syntax; an invalid pattern never matches) |

Combine with `&`, not `and`: `and` raises `TypeError` instead of silently dropping a comparison.

## See which Condition selected a Policy

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
meta = {"app": "support-bot"}
result = client.events.check(Event.user("My card number is 4111 1111 1111 1111", metadata=meta))

for policy_result in (result.policies or {}).values():
    selected_by = [condition.name for condition in policy_result.enabled_by_conditions or []]
    print(policy_result.name, policy_result.flagged, selected_by)
```

## When nothing runs

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
result = client.events.check(Event.user("hello"))  # no metadata
result.checked  # False
result.note  # "No policies or metrics were selected for this Event"
```

A stream does not report "not checked": with no matching Condition every batch passes. Checklist when
`result.checked` is `False`:

1. The Condition is `Active` and attached to the Environment you sent.
2. The path matches exactly: `user.region` needs `{"user": {"region": ...}}`, not `{"user.region": ...}`. A
   missing field never matches, except with `.not_exists()`.
3. The type matches: `field("user.age") >= 18` needs a number, not `"18"`.
4. The Policy selects this Event type and field, and its `role_list` is empty or includes the Event's role
   (`["assistant"]` skips user messages and `tool/arguments` sent without `role="assistant"`).

## Inline Policies

Policies sent with the check need no Condition: see [Inline Policies](inline-policies.md).
