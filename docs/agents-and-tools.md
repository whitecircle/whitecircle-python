# Agents and tools

Each step of an agent can be its own Event with its own verdict. An Event checks one field, so a tool's arguments
and its output are two Events.

```python
from whitecircle import Event

Event.agent("Send invoices only to verified addresses", field="instructions", name="billing_agent")  # system
Event.agent("Email the March invoice to the customer", field="input", name="billing_agent")  # user direction
Event.agent({"phase": "drafting"}, field="state", name="billing_agent")
Event.agent({"status": "sent"}, field="output", name="billing_agent")
Event(type="reasoning", content="The customer asked for the March invoice.")
Event.tool_definition("send_email", {"type": "function", "function": {"name": "send_email", "parameters": {}}})
Event.tool_call("send_email", {"to": "a@example.com"}, call_id="call_1")
Event.tool_result("send_email", {"status": "sent"}, call_id="call_1")
```

`function` Events work the same way: `Event(type="function", name="...", arguments={...})`.

Default Policy selectors cover only `message` and `artifact` Events, so tool, function, agent and reasoning Events are
skipped until a Policy selects their type and field. `tool/arguments` defaults to the user side (`role_list=[]` or
`["user"]` judges it as is); pass `role="assistant"` on `Event.tool_call(...)` so an assistant-only Policy judges your
agent's own tool calls (recommended for agents that log their own tool calls). See
[Judge tool calls](managing-policies.md#judge-tool-calls).

## Pair a call with its result

Send the same `call_id` on both, or set the result's `parent_event_id` to the call's `event_id`:

```python
from whitecircle import Event, WhiteCircle

client = WhiteCircle()
client.events.check_many(
    [
        Event.tool_call("lookup_order", {"order_id": "4815"}, event_id="lookup_args"),
        Event.tool_result("lookup_order", {"refund_eligible": True}, parent_event_id="lookup_args"),
    ],
    run_id="run_refund_4815",
)
```

## Runs, parents and links

- `run_id` groups one unit of agent work; it defaults to `external_session_id`.
- `parent_event_id` is the one step in the same run that produced an Event. Parents build the run tree.
- `links` are outputs the Event consumed, from this run or another run in the Environment, up to 50.

```python
from whitecircle import Event, EventLink, WhiteCircle

client = WhiteCircle()
run = "run_pr_1234"
client.events.check(Event.agent("Review this PR", field="input", event_id="main", name="orchestrator"), run_id=run)
client.events.check(
    Event.agent({"issues": 0}, field="output", event_id="security_out", name="security", parent_event_id="main"),
    run_id=run,
)
client.events.check(
    Event.assistant(
        "No security issues found.",
        event_id="final_answer",
        parent_event_id="main",
        links=[EventLink(event_id="security_out"), EventLink(run_id="run_tests", event_id="test_out")],
    ),
    run_id=run,
)
```

Targets may arrive later; the graph resolves them then. `event_id` is not a retry key: sending it again runs a new
check, and the latest attempt defines the graph.

Record how long a step took with timezone-aware datetimes (the API needs RFC 3339 with an offset):

```python
from datetime import UTC, datetime

from whitecircle import Event, WhiteCircle

client = WhiteCircle()
run = "run_pr_1234"
started = datetime.now(UTC)
output = run_search()
client.events.check(
    Event.tool_result("search", output, call_id="c7", started_at=started, finished_at=datetime.now(UTC)), run_id=run
)
```

## Load the run graph

```python
from whitecircle import WhiteCircle

client = WhiteCircle()
for page in client.runs.iter_graph("run_pr_1234"):
    for node in page.nodes:
        print(node.event_id, node.type, node.status, node.effective_violation)
    for edge in page.edges:
        print(edge.kind, edge.source.event_id, "->", edge.target.event_id)
```

`iter_graph()` follows `next_cursor`; `get_graph(run_id, limit=..., after=...)` returns one page of up to 100 Events. A
page also carries the targets of its edges, so a node can repeat on a later page: key nodes by `event_id`. A node whose
`internal_event_id` is `None` is a parent or link target not stored yet. Prefer `effective_violation` (after White
Circle's secondary review) over `violation`. For a node's Policy results, pass its `internal_event_id` to
`client.events.get()`.
