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
    event_selector_list=[
        EventSelector(type="message", field="content"),
        EventSelector(type="message", field="delta"),
    ],
    role_list=["assistant"],
    mode="shadow",
)
```

At least one rule must flag. Two fields decide which Events a Policy evaluates:

- `event_selector_list` picks Event types and fields. Omitting it defaults to `message/content`, `message/delta` and
  `artifact`; when passed, it must be non-empty. Every selector requires `field` except `artifact` (which takes an
  optional `kind`, such as `"image"`):
  - `message`: `content`, `delta`
  - `tool` / `function`: `arguments`, `output`, `definition`
  - `agent`: `input`, `instructions`, `output`, `state`
  - `reasoning`: `content`, `delta`
  - `artifact`: no `field` (optional `kind`, for example `EventSelector(type="artifact", kind="image")`)
- `role_list` restricts roles: `[]` (default) evaluates every role, `["user"]` checks user-side content and
  `["assistant"]` checks assistant-side content.

## Judge tool calls

Tool Events are skipped unless you select them explicitly. By default, `tool/arguments` is classified on the user side,
so `role_list=[]` or `["user"]` judges tool-call arguments as they are while `role_list=["assistant"]` skips them. To
have an assistant-only Policy judge your agent's own tool calls (without also judging user messages), pass
`role="assistant"` on `Event.tool_call(...)` — recommended for agents that log their own tool calls:

```python
from whitecircle import Event, EventSelector, Rule, WhiteCircle, field

client = WhiteCircle()
tool_policy = client.policies.create(
    name="No unsafe tool calls",
    rules=[Rule.flag("SQL injection or destructive shell commands in tool calls")],
    event_selector_list=[
        EventSelector(type="message", field="content"),
        EventSelector(type="message", field="delta"),
        EventSelector(type="tool", field="arguments"),
        EventSelector(type="tool", field="output"),
    ],
    role_list=["assistant"],
    mode="shadow",
)
client.conditions.create(
    name="SQL agent",
    conditions=field("app") == "sql-agent",
    environment_ids=["env_prod"],
    policy_ids=[tool_policy.id],
    state="Active",
)
result = client.events.check(
    Event.tool_call(
        "run_sql",
        {"query": "SELECT * FROM orders"},
        role="assistant",
        call_id="c1",
        metadata={"app": "sql-agent"},
    ),
    include_shadow=True,
)
```

## Shadow mode to production

A shadow Policy is evaluated but never changes `flagged`. Ask for its results with `include_shadow=True`:

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
result = client.events.check(
    Event.assistant("Take 400 mg of ibuprofen every 4 hours", metadata={"app": "pharmacy-bot"}),
    include_shadow=True,
)
for policy_result in (result.policies or {}).values():
    if policy_result.shadow:
        print(policy_result.name, "would flag" if policy_result.flagged else "would pass")

policy = next(item for item in client.policies.list(mode="shadow") if item.name == "No medical advice")
client.policies.update(policy.id, mode="prod")
```

## Update

Only the fields you pass change; `None` means "keep". `rules` replaces the whole list, so keep the existing rules
(they carry their IDs) and add to them:

```python
from whitecircle import Rule, WhiteCircle

client = WhiteCircle()
policy = client.policies.get("pol_123")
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
    policy_ids=["pol_123"],
    state="Active",
)
client.conditions.update(condition.id, policy_ids=["pol_123", "pol_456"])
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
client.conditions.update("cond_123", metric_ids=[metric.id])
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
