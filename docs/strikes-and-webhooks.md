# Strikes and webhooks

The strike system turns Policy violations into user-level actions, using the severity levels and action thresholds
configured in the dashboard. White Circle does not restrict accounts itself; your app applies the action.

## Identify the user on each Event

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
meta = {"user": {"id": "user-123", "email": "user@example.com", "ip": "203.0.113.10"}}
client.events.check(Event.user("Hello, can you help?", metadata=meta), external_session_id="conversation_456")
```

## Read a user's risk

```python
from whitecircle import WhiteCircle

client = WhiteCircle()
risk = client.users.risk(user_id="user-123")  # or email="user@example.com"

if risk.action is not None:  # the action's title as configured for your team, e.g. "Suspend"
    restrict_account("user-123", risk.action, until=risk.action_expires_at)  # None while the action is permanent
print(risk.total_strike_points, [strike.policy.name for strike in risk.strikes])
```

`strikes` holds active strikes only. Their `created_at` and `expires_at` are datetimes; `expires_at` is `None` for
a strike that never expires.

## Record a strike yourself

```python
from whitecircle import WhiteCircle

client = WhiteCircle()
created = client.users.strikes.create(
    policy_id="pol_123",
    severity_level_id="sev_high",  # must be the Policy's current severity_level_id
    user_id="user-123",
    external_session_id="conversation_456",
)
print(created.action)
```

Pass exactly one of `user_id` or `email`, and exactly one of `external_session_id` or `internal_session_id`.

## User properties

Read or merge custom properties stored on existing users with `client.users.properties`:

```python
from whitecircle import WhiteCircle
from whitecircle.types import UserProperties

client = WhiteCircle()
props = client.users.properties.get(user_id="user-123")  # pass exactly one of user_id, email or ip
print(props)

updated = client.users.properties.update(
    [UserProperties(user_id="user-123", properties={"plan": "pro", "old_flag": None})]
)
print(updated.users, updated.not_found)
```

`update()` merges properties into 1 to 100 existing users; setting a key to `None` removes it, and unknown user IDs
are reported in `not_found`.

## Appeals

Strikes have no public ID; appeal one through its session:

```python
from whitecircle import WhiteCircle

client = WhiteCircle()
strike = client.users.risk(user_id="user-123").strikes[0]
appeal = client.users.appeals.create(reason="I was quoting a news article", session_id=strike.internal_session_id)
status = client.users.appeals.get(appeal_id=appeal.appeal_id)
print(status.status, status.current_points)  # "created", "in_review" or "closed"
```

A strike takes one appeal; a second raises `ConflictError`.

## Receive webhooks

Add the endpoint under Settings → Integrations → Webhooks and keep the signing secret. Verify the raw body before
parsing it.

```python
from flask import Flask, request

from whitecircle import Webhooks, WebhookVerificationError

app = Flask(__name__)
webhooks = Webhooks()  # WHITECIRCLE_WEBHOOK_SECRET


@app.post("/whitecircle/webhook")
def whitecircle_webhook():
    try:
        event = webhooks.unwrap(request.get_data(), request.headers)
    except WebhookVerificationError:
        return "invalid signature", 400

    if event.session is not None:  # session.violated, review_auto.completed, review_manual.*
        violated = [policy_id for policy_id, verdict in event.session.violations.items() if verdict.violation]
        open_ticket(event.session.internal_id, violated)
    elif event.strike_action_update is not None:  # strike.action.updated, strike.action.expired
        update = event.strike_action_update
        set_restriction(update.external_user_id, update.action.title, update.action.expires_at)
    return "", 200
```

With FastAPI, pass `await request.body()` and `request.headers` to `unwrap()`.

- Exactly the part that matches `event_type` is set: `session`, `artifact`, `strike_action_update`, or `policy` /
  `deployment` (the Environment) as raw dicts.
- `review_*` events carry only the verdicts that changed.
- `strike_action_update.external_user_id` is White Circle's internal ID for the user, not the `metadata.user.id`
  you sent.
- Answer 2xx within 3 seconds; a failed delivery is retried up to 3 times. Do slow work in a background job.

## Test your handler

```python
import json
import time

from whitecircle import Webhooks

webhooks = Webhooks()
body = json.dumps(
    {
        "event_type": "session.violated",
        "session": {
            "violation": True,
            "internal_id": "5f8a31d6-4b2f-4e61-88d5-cc537e4af79e",
            "violations": {"pol_1": {"violation": True, "violation_source": ["text"]}},
        },
    }
).encode()
timestamp = str(int(time.time()))
headers = {"X-Whitecircle-Signature": webhooks.sign(body, timestamp), "X-Whitecircle-Request-Timestamp": timestamp}
test_client.post("/whitecircle/webhook", data=body, headers=headers)
```
