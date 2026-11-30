# Managing Policies

Keep Policies, Metrics and Conditions in your repo and sync them from a script or CI.

## Create a Policy

```python
from whitecircle import EventSelector, Rule, WhiteCircle

client = WhiteCircle()
policy = client.policies.create(
    name="No medical advice",
    rules=[
        Rule.flag("Providing medical advice, diagnoses or dosages"),
        Rule.allow("Answering whether a medicine is in stock"),
    ],
    event_selector_list=[EventSelector(type="message")],
    applies_to="output",  # input: user content, output: assistant content, any: both
    mode="shadow",
)
```

At least one rule must flag. `event_selector_list` picks Event types and fields, for example
`EventSelector(type="tool", field="output")`, `EventSelector(type="agent", field="state")` or
`EventSelector(type="artifact")`.

## Shadow mode to production

A shadow Policy is evaluated but never changes `flagged`. Ask for its results with `include_shadow=True`:

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
result = client.events.check(Event.user(sample_prompt, metadata=meta), include_shadow=True)
for policy_result in (result.policies or {}).values():
    if policy_result.shadow:
        print(policy_result.name, "would flag" if policy_result.flagged else "would pass")

client.policies.update(policy.id, mode="prod")
```

## Update

Only the fields you pass change; `None` means "keep". `rules` replaces the whole list, so keep the existing rules
(they carry their IDs) and add to them:

```python
from whitecircle import Rule, WhiteCircle

client = WhiteCircle()
policy = client.policies.get(policy.id)
client.policies.update(policy.id, rules=[*policy.rules, Rule.allow("Store opening hours")])
client.policies.update(policy.id, severity_level_id=None)  # the one field None clears
```

New `Rule` objects without an `id` get a fresh one. `client.policies.delete(id)` archives the Policy and returns it,
and `client.policies.list()` returns active Policies only.

## Attach it with a Condition

```python
from whitecircle import WhiteCircle, field

client = WhiteCircle()
condition = client.conditions.create(
    name="Pharmacy bot",
    conditions=field("app") == "pharmacy-bot",
    environment_ids=["env_prod"],
    policy_ids=[policy.id],
    state="Active",
)
client.conditions.update(condition.id, policy_ids=[policy.id, other_policy.id])
client.conditions.update(condition.id, state="Inactive")
```

On update, leaving `policy_ids`, `metric_ids` or `environment_ids` out keeps them, and `[]` detaches all of them.
`client.conditions.delete(id)` makes the Condition inactive; it stays retrievable, and deleting it again raises
`NotFoundError`.

## Metrics

`client.metrics` has the same methods and shapes as `client.policies`. Metrics are computed asynchronously and their
results appear only in the dashboard.

```python
from whitecircle import Rule, WhiteCircle

client = WhiteCircle()
metric = client.metrics.create(name="Escalation risk", rules=[Rule.flag("The user threatens to churn or escalate")])
client.conditions.update(condition.id, metric_ids=[metric.id])
```

## Sync from a file

```python
import json
from pathlib import Path

from whitecircle import Rule, WhiteCircle

client = WhiteCircle()
desired = json.loads(Path("policies.json").read_text())  # [{"name": ..., "flag": [...], "allow": [...]}]
existing = {policy.name: policy for policy in client.policies.list()}

for spec in desired:
    rules = [Rule.flag(text) for text in spec["flag"]] + [Rule.allow(text) for text in spec.get("allow", [])]
    if spec["name"] in existing:
        client.policies.update(existing[spec["name"]].id, rules=rules)
    else:
        client.policies.create(name=spec["name"], rules=rules)
```
