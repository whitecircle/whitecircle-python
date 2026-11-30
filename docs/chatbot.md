# Recipe: support chatbot

An async support bot that checks the user's message before calling the model, streams the reply and shows only
checked text, and checks its tool calls. Every call sends only the new Event; earlier Events with the same
`external_session_id` are the context ([Context and resets](context.md)).

```python
from typing import Any

from whitecircle import AsyncWhiteCircle

wc = AsyncWhiteCircle()  # WHITECIRCLE_API_KEY, WHITECIRCLE_ENVIRONMENT_ID


def metadata_for(user: User) -> dict[str, Any]:
    # Conditions select Policies by these fields; see metadata-and-conditions.md.
    return {"app": "support-bot", "user": {"id": user.id, "region": user.region, "plan": user.plan}}
```

## 1. Check the user's message

```python
from whitecircle import AsyncWhiteCircle, Event

wc = AsyncWhiteCircle()


async def handle_message(user: User, conversation_id: str, text: str) -> None:
    meta = metadata_for(user)
    check = await wc.events.check(Event.user(text, metadata=meta), external_session_id=conversation_id)
    if check.flagged:
        await send_to_client("I can't help with that request.")
        return
    await answer(conversation_id, meta)
```

## 2. Stream the reply

```python
from typing import Any

from whitecircle import AsyncWhiteCircle

wc = AsyncWhiteCircle()


async def answer(conversation_id: str, meta: dict[str, Any]) -> None:
    reply = wc.events.check_stream(
        llm_tokens(conversation_id),  # AsyncIterator[str] from your model
        external_session_id=conversation_id,
        metadata=meta,
    )
    async for text in reply:
        await send_to_client(text)

    if reply.result.flagged:
        await send_to_client("\n\nSorry, I can't continue with that.")
```

A flagged batch stops the stream and closes `llm_tokens()`, so the model stops generating. White Circle stores the
reply as the assistant message of the conversation. Error handling is in [Streaming replies](streaming.md#errors).

## 3. Check tool calls

Tool output is a common source of leaked data. Check arguments before running the tool and output before the model
sees it; the same `call_id` pairs them.

```python
from typing import Any

from whitecircle import AsyncWhiteCircle, Event

wc = AsyncWhiteCircle()


async def lookup_order(conversation_id: str, meta: dict[str, Any], order_id: str) -> dict[str, Any]:
    call_id = f"call-{order_id}"
    call = await wc.events.check(
        Event.tool_call("lookup_order", {"order_id": order_id}, call_id=call_id, metadata=meta),
        external_session_id=conversation_id,
    )
    if call.flagged:
        raise PermissionError("tool call blocked")

    output = await orders_api.get(order_id)
    result = await wc.events.check(
        Event.tool_result("lookup_order", output, call_id=call_id, metadata=meta),
        external_session_id=conversation_id,
    )
    return redact(output) if result.flagged else output
```

For a bot that already has history, backfill it first, and send `Event.reset(summary)` when the bot compacts its
history; both are in [Context and resets](context.md).
