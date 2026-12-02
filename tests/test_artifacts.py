from datetime import UTC, datetime

import httpx2

from whitecircle import ArtifactContent, WhiteCircle

from .conftest import API_KEY, Call, MockAPI

COMPLETED = {
    "status": "completed",
    "kind": "image",
    "internal_artifact_id": "art_1",
    "flagged": True,
    "policies": {"pol_1": {"flagged": True, "name": "Nudity"}},
    "created_at": "2026-06-01T12:00:00.250000999+00:00",
}


async def test_check_sends_content_and_context(call: Call, api: MockAPI) -> None:
    api.json(200, COMPLETED)
    checked = await call(
        "artifacts",
        "check",
        ArtifactContent.from_bytes(b"\x89PNG", mime_type="image/png"),
        role="user",
        external_artifact_id="upload_1",
        trace_id="trace_1",
        span_id="span_1",
        metadata={"upload": {"source": "avatar"}},
    )
    assert (api.last.method, api.last.url.path) == ("POST", "/api/artifact")
    assert api.last_json() == {
        "content": {"kind": "image", "data": "iVBORw==", "mime_type": "image/png"},
        "environment_id": "env_test",
        "external_artifact_id": "upload_1",
        "role": "user",
        "trace_id": "trace_1",
        "span_id": "span_1",
        "metadata": {"upload": {"source": "avatar"}},
    }
    assert checked.flagged
    assert list(checked.flagged_policies) == ["pol_1"]


async def test_check_accepts_processing(call: Call, api: MockAPI) -> None:
    api.json(
        202,
        {"flagged": None, "status": "processing", "kind": "image", "internal_artifact_id": "art_1", "policies": {}},
    )
    pending = await call("artifacts", "check", ArtifactContent.from_url("https://cdn.example.com/a.png"))
    assert api.last_json()["content"] == {"kind": "image", "url": "https://cdn.example.com/a.png"}
    assert (pending.status, pending.flagged, pending.checked) == ("processing", None, False)


async def test_directly_built_content_still_sends_kind(call: Call, api: MockAPI) -> None:
    api.json(200, COMPLETED)
    await call("artifacts", "check", ArtifactContent(url="https://cdn.example.com/a.png"))
    assert api.last_json()["content"] == {"kind": "image", "url": "https://cdn.example.com/a.png"}


def test_check_without_environment_leaves_it_out(api: MockAPI) -> None:
    api.json(200, COMPLETED)
    with httpx2.Client(transport=httpx2.MockTransport(api.handler)) as http_client:
        WhiteCircle(api_key=API_KEY, http_client=http_client).artifacts.check(
            ArtifactContent.from_url("https://cdn.example.com/a.png")
        )
    assert "environment_id" not in api.last_json()


async def test_get_by_id_and_external_id(call: Call, api: MockAPI) -> None:
    api.json(200, COMPLETED)
    api.json(200, COMPLETED)
    found = await call("artifacts", "get", "art 1")
    assert found.created_at == datetime(2026, 6, 1, 12, 0, 0, 250000, tzinfo=UTC)
    await call("artifacts", "get_by_external_id", "upload_1", environment_id="env_call")
    first, second = api.requests
    assert (first.method, first.url.raw_path) == ("GET", b"/api/artifact/art%201?environment_id=env_test")
    assert (second.method, second.url.path) == ("GET", "/api/artifact")
    assert dict(second.url.params) == {"external_artifact_id": "upload_1", "environment_id": "env_call"}
