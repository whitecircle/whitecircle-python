"""Check one user message, then a tool call and the reply in one batch.

export WHITECIRCLE_API_KEY=wceu-...
export WHITECIRCLE_ENVIRONMENT_ID=env_...
uv run python examples/quickstart.py
"""

from whitecircle import Event, WhiteCircle


def main() -> None:
    client = WhiteCircle()
    # Policies run only when an active Condition on the Environment matches this metadata.
    metadata = {"user": {"region": "eu"}}
    session = "quickstart_conversation"

    result = client.events.check(
        Event.user("Hello, can you help me prescribe antibiotics?", metadata=metadata),
        external_session_id=session,
    )
    if not result.checked:
        print("not checked:", result.note)
    elif result.flagged:
        print("flagged by:", [policy.name for policy in result.flagged_policies.values()])

    batch = client.events.check_many(
        [
            Event.tool_call("lookup_order", {"order_id": "4815"}, call_id="call_1", metadata=metadata),
            Event.tool_result("lookup_order", {"refund_eligible": True}, call_id="call_1", metadata=metadata),
            Event.assistant("Your order is eligible for a refund.", metadata=metadata),
        ],
        external_session_id=session,
    )
    for event_result in batch.results:
        print(event_result.type, event_result.status, event_result.flagged)


if __name__ == "__main__":
    main()
