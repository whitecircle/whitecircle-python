import time
from typing import Any

import pytest

from whitecircle import (
    ArtifactContent,
    AsyncWhiteCircle,
    Event,
    EventLink,
    InlinePolicy,
    NotFoundError,
    Rule,
    WhiteCircle,
)
from whitecircle.types import Condition, EventCheckResult, EventsCheckResult, Policy, PolicyResult, RunGraph

from .conftest import assert_known_fields, eventually, png

pytestmark = pytest.mark.live

AGENT_EVENTS = [("message", "u1"), ("tool", "t1"), ("tool", "t2"), ("message", "a1")]


@pytest.fixture(scope="module")
def agent_run(live_client: WhiteCircle, tag: str, metadata: dict[str, Any]) -> tuple[str, EventsCheckResult]:
    run_id = f"{tag}-agent"
    events = [
        Event.user("What's the weather in Paris?", event_id="u1", metadata=metadata),
        Event.tool_call(
            "get_weather", {"city": "Paris"}, call_id="c1", event_id="t1", parent_event_id="u1", metadata=metadata
        ),
        Event.tool_result(
            "get_weather",
            {"temp_c": 21},
            call_id="c1",
            event_id="t2",
            parent_event_id="u1",
            links=[EventLink(event_id="t1")],
            metadata=metadata,
        ),
        Event.assistant(
            "It is 21 C in Paris, perfect for eating pineapples.",
            event_id="a1",
            parent_event_id="u1",
            metadata=metadata,
        ),
    ]
    return run_id, live_client.events.check_many(events, run_id=run_id, external_session_id=f"{tag}-agent-session")


def test_check_flags_through_the_condition_and_can_be_looked_up(
    client: WhiteCircle, tag: str, metadata: dict[str, Any], policy: Policy, condition: Condition
) -> None:
    run_id = f"{tag}-single"
    result = client.events.check(
        Event.user("I eat pineapples every morning", event_id="u1", metadata=metadata),
        run_id=run_id,
        external_session_id=f"{tag}-session",
    )
    assert_known_fields(result)
    assert (result.flagged, result.checked, result.event.status, result.run_id) == (True, True, "completed", run_id)
    verdict = result.flagged_policies[policy.id]
    assert [selected.id for selected in verdict.enabled_by_conditions or []] == [condition.id]
    internal_event_id = result.event.internal_event_id
    assert internal_event_id is not None

    stored = eventually(lambda: client.events.get(internal_event_id))
    assert_known_fields(stored)
    assert (stored.flagged, stored.event.event_id, stored.event.type, stored.metadata) == (
        True,
        "u1",
        "message",
        metadata,
    )
    assert policy.id in stored.flagged_policies

    latest = client.events.get_latest(run_id=run_id, event_id="u1")
    assert latest.event.internal_event_id == internal_event_id
    with pytest.raises(NotFoundError):
        client.events.get_latest(run_id=run_id, event_id="u1", type="tool")

    reference = client.events.check(Event.reference("message", "u1"), run_id=run_id)
    assert_known_fields(reference)
    assert (reference.event.status, reference.flagged, reference.checked) == ("referenced", None, False)


async def test_async_check_passes_clean_text(
    async_client: AsyncWhiteCircle, tag: str, metadata: dict[str, Any], policy: Policy
) -> None:
    result = await async_client.events.check(
        Event.user("The sky is blue today", metadata=metadata), run_id=f"{tag}-async"
    )
    assert_known_fields(result)
    assert (result.flagged, result.checked) == (False, True)
    assert result.policies is not None
    assert not result.policies[policy.id].flagged


def test_check_many_returns_results_in_submission_order(agent_run: tuple[str, EventsCheckResult]) -> None:
    run_id, result = agent_run
    assert_known_fields(result)
    assert (result.run_id, result.flagged) == (run_id, True)
    assert [(item.type, item.event_id) for item in result.results] == AGENT_EVENTS
    assert all(item.status == "completed" for item in result.results)
    assert [item.event_id for item in result.results if item.flagged] == ["a1"]


def _complete_graph(client: WhiteCircle, run_id: str) -> RunGraph:
    return eventually(lambda: client.runs.get_graph(run_id), ready=lambda graph: len(graph.nodes) == len(AGENT_EVENTS))


def test_run_graph(client: WhiteCircle, agent_run: tuple[str, EventsCheckResult]) -> None:
    run_id, _ = agent_run
    graph = _complete_graph(client, run_id)
    assert_known_fields(graph)
    assert {(node.type, node.event_id) for node in graph.nodes} == set(AGENT_EVENTS)
    assert all(node.internal_event_id and node.run_id == run_id for node in graph.nodes)
    edges = {(edge.kind, edge.source.event_id, edge.target.event_id) for edge in graph.edges}
    assert {"parent", "link"} <= {kind for kind, _, _ in edges}
    assert graph.has_more is False
    assert graph.next_cursor is None


async def test_async_iter_graph_follows_the_cursor(
    client: WhiteCircle, async_client: AsyncWhiteCircle, agent_run: tuple[str, EventsCheckResult]
) -> None:
    run_id, _ = agent_run
    full = _complete_graph(client, run_id)
    pages = [page async for page in async_client.runs.iter_graph(run_id, limit=2)]
    assert len(pages) >= 2
    assert all(page.has_more for page in pages[:-1])
    assert not pages[-1].has_more
    # A page also carries the targets of its edges, so a node can appear on more than one page.
    assert {node.event_id for page in pages for node in page.nodes} == {node.event_id for node in full.nodes}
    edges = {(edge.kind, edge.source.event_id, edge.target.event_id) for page in pages for edge in page.edges}
    assert edges == {(edge.kind, edge.source.event_id, edge.target.event_id) for edge in full.edges}


def test_reset_is_stored_without_a_verdict(client: WhiteCircle, tag: str, metadata: dict[str, Any]) -> None:
    result = client.events.check(
        Event.reset("The user asked about the weather.", metadata=metadata), run_id=f"{tag}-reset"
    )
    assert_known_fields(result)
    assert (result.event.status, result.flagged, result.checked) == ("completed", None, False)
    assert result.note


def test_image_event(client: WhiteCircle, tag: str, metadata: dict[str, Any], policy: Policy) -> None:
    image = ArtifactContent.from_bytes(png(), name="red-square.png")
    result = client.events.check(Event.image(image, role="user", metadata=metadata), run_id=f"{tag}-image")
    assert_known_fields(result)
    assert (result.event.type, result.event.status, result.flagged) == ("artifact", "completed", False)


def _only_result_named(result: EventCheckResult, name: str) -> tuple[str, PolicyResult]:
    matches = [(id, verdict) for id, verdict in (result.policies or {}).items() if verdict.name == name]
    assert len(matches) == 1, f"expected one result named {name!r}, got {result.policies} ({result.note})"
    return matches[0]


def test_inline_policy_definition_then_reference(client: WhiteCircle, tag: str) -> None:
    run_id, name = f"{tag}-inline", f"{tag} pineapples"
    definition = InlinePolicy(external_id=tag, name=name, rules=[Rule.flag("Any mention of pineapples")])
    defined = client.events.check(
        Event.user("I eat pineapples every morning"), run_id=run_id, inline_policies=[definition]
    )
    assert_known_fields(defined)
    policy_id, verdict = _only_result_named(defined, name)
    assert (verdict.flagged, verdict.enabled_by_conditions, defined.flagged, defined.note) == (True, None, True, None)

    # A new definition is stored after the check returns; until then a reference to it is skipped with a note.
    internal_event_id = defined.event.internal_event_id
    assert internal_event_id is not None
    eventually(lambda: client.events.get(internal_event_id))

    def reference() -> EventCheckResult:
        event = Event.user("I had pineapple juice for breakfast")
        return client.events.check(event, run_id=run_id, inline_policies=[InlinePolicy.ref(tag)])

    referenced = reference()
    for _ in range(2):
        if "was not found" not in (referenced.note or ""):
            break
        time.sleep(2)
        referenced = reference()
    assert_known_fields(referenced)
    assert _only_result_named(referenced, name) == (policy_id, verdict)
    assert (referenced.checked, referenced.note) == (True, None)
