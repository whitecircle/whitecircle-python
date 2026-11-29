"""Stream an assistant reply through White Circle and print only the text that passed.

export WHITECIRCLE_API_KEY=wceu-...
export WHITECIRCLE_ENVIRONMENT_ID=env_...
uv run python examples/stream_reply.py
"""

import asyncio
from collections.abc import AsyncIterator

from whitecircle import AsyncWhiteCircle


async def model_tokens() -> AsyncIterator[str]:
    # Stands in for your model's token stream.
    for token in ["Your order ", "is eligible ", "for a refund. ", "I can start ", "that now."]:
        await asyncio.sleep(0.05)
        yield token


async def main() -> None:
    async with AsyncWhiteCircle() as client:
        reply = client.events.check_stream(
            model_tokens(),
            external_session_id="support_conversation_123",
            metadata={"user": {"region": "eu"}},
        )
        async for text in reply:
            print(text, end="", flush=True)
        print()
        if reply.result.flagged:
            print("Sorry, I can't help with that.", [policy.name for policy in reply.result.policies])
        print("outcome:", reply.result.outcome, "event:", reply.result.internal_event_id)


if __name__ == "__main__":
    asyncio.run(main())
