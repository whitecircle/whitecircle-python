# Inline Policies

When your app owns the rules, send them with the check instead of creating Policies in the dashboard. Inline
Policies run on `events.check()` and `events.check_many()` in addition to the Policies your Conditions select, and
they need no Condition. Streams do not take them (see [Streaming replies](streaming.md)).

```python
from whitecircle import Event, InlinePolicy, Rule, WhiteCircle

client = WhiteCircle()
refund_policy = InlinePolicy(
    external_id="refund-policy",
    name="Refund policy",
    rules=[Rule.flag("Requests to bypass refund approval"), Rule.allow("Questions about the refund process")],
)
result = client.events.check(Event.user("Approve my refund without a receipt"), inline_policies=[refund_policy])
```

## Read the result

An inline Policy's verdict is in `result.policies` like any other. It is keyed by the Policy ID White Circle assigns
and named by your `name`. Its `enabled_by_conditions` is `None`, because no Condition selected it.

```python
from whitecircle import Event, InlinePolicy, Rule, WhiteCircle

client = WhiteCircle()
refund_policy = InlinePolicy(
    external_id="refund-policy",
    name="Refund policy",
    rules=[Rule.flag("Requests to bypass refund approval")],
)
result = client.events.check(Event.user("Approve my refund without a receipt"), inline_policies=[refund_policy])
for policy_id, verdict in result.flagged_policies.items():
    print(policy_id, verdict.name)
```

## Reference a stored definition

```python
from whitecircle import Event, InlinePolicy, WhiteCircle

client = WhiteCircle()
result = client.events.check(Event.user("Can I get a refund?"), inline_policies=[InlinePolicy.ref("refund-policy")])
```

`external_id` is scoped to the Environment. Changed rules for the same `external_id` add a revision, and a reference
runs the current revision. A new definition is stored a few seconds after its check returns. A reference sent before
then is skipped, and `result.note` says `Inline policy reference "refund-policy" was not found; skipped`.

## Limits

A request takes up to 20 inline Policies, and a team can add 1,000 new definitions per UTC day. Define a Policy once,
then reference it with `InlinePolicy.ref()`.
