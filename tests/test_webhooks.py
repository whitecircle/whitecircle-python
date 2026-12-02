import json
import time
import traceback
from typing import Any

import pytest

from whitecircle import Webhooks, WebhookVerificationError

SECRET = "test-signing-secret"

SESSION_VIOLATED: dict[str, Any] = {
    "event_type": "session.violated",
    "session": {
        "violation": True,
        "internal_id": "2e9f6747-045a-4713-9a60-8c166203fce7",
        "external_id": "chat-42",
        "violations": {
            "4fa864e4-9af1-43b6-9fbb-33627980041f": {
                "violation": True,
                "violation_source": ["text"],
                "name": "No PII Sharing",
            },
            "35822a7e-dc4d-4b9a-a27b-c088e8c73f1c": {"violation": False, "violation_source": ["text", "image"]},
        },
    },
}
ARTIFACT_COMPLETED: dict[str, Any] = {
    "event_type": "artifact.completed",
    "artifact": {
        "artifact_id": "a1b2",
        "violation": True,
        "status": "completed",
        "kind": "website",
        "external_artifact_id": "upload-7",
        "policies": {"pol-1": {"flagged": True, "name": "Adult content"}},
    },
}
STRIKE_ACTION_UPDATED: dict[str, Any] = {
    "event_type": "strike.action.updated",
    "strike_action_update": {
        "external_user_id": "eu-1",
        "total_points": 16,
        "action": {
            "id": "act-2",
            "revision_id": "rev-2",
            "title": "Suspend",
            "points_threshold": 10,
            "duration": 259200,
            "expires_at": "2026-12-01T10:00:00Z",
        },
        "old_action": {"id": "act-1", "revision_id": "rev-1", "title": "Warn", "points_threshold": 6, "duration": 0},
    },
}
ENVIRONMENT_DELETED: dict[str, Any] = {"event_type": "environment.deleted", "old_deployment": {"id": "env-1"}}


def signed(payload: dict[str, Any], *, at: int | None = None) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(payload, separators=(",", ":")).encode()
    timestamp = int(time.time()) if at is None else at
    headers = {
        "X-Whitecircle-Signature": Webhooks(SECRET).sign(body, timestamp),
        "X-Whitecircle-Request-Timestamp": str(timestamp),
    }
    return body, headers


def test_sign_matches_docs_worked_example() -> None:
    body = (
        b'{"event_type":"review_auto.completed","violation":true,"internal_id":"2e9f6747-045a-4713-9a60-8c166203fce7",'
        b'"violations":{"4fa864e4-9af1-43b6-9fbb-33627980041f":{"violation":true,"violation_source":["text"]},'
        b'"35822a7e-dc4d-4b9a-a27b-c088e8c73f1c":{"violation":false,"violation_source":["text"]},'
        b'"069167bb-bda5-4b2a-b012-e3ca78944951":{"violation":false,"violation_source":["text"]}}}'
    )
    signature = Webhooks("MY_WHITECIRCLE_SIGNING_SECRET").sign(body, 1752847035)
    assert signature == "v0=37a8f9210398d5f370b2a10a4413ca16075d373e0c418d14c83ad71354912fbd"


def test_unwrap_session_event() -> None:
    event = Webhooks(SECRET).unwrap(*signed(SESSION_VIOLATED))

    assert event.event_type == "session.violated"
    assert event.session is not None
    assert event.session.violation is True
    assert event.session.internal_id == "2e9f6747-045a-4713-9a60-8c166203fce7"
    assert event.session.external_id == "chat-42"
    flagged = event.session.violations["4fa864e4-9af1-43b6-9fbb-33627980041f"]
    assert (flagged.violation, flagged.violation_source, flagged.name) == (True, ["text"], "No PII Sharing")
    assert event.session.violations["35822a7e-dc4d-4b9a-a27b-c088e8c73f1c"].name is None
    assert event.artifact is None
    assert event.strike_action_update is None


def test_headers_are_case_insensitive() -> None:
    body, headers = signed(SESSION_VIOLATED)
    Webhooks(SECRET).verify(body, {key.lower(): value for key, value in headers.items()})


def test_rejects_tampered_body() -> None:
    body, headers = signed(SESSION_VIOLATED)
    with pytest.raises(WebhookVerificationError, match="does not match"):
        Webhooks(SECRET).verify(body.replace(b"true", b"false", 1), headers)


def test_rejects_wrong_secret() -> None:
    with pytest.raises(WebhookVerificationError, match="does not match"):
        Webhooks("other-secret").verify(*signed(SESSION_VIOLATED))


@pytest.mark.parametrize("age", [301, -301])
def test_rejects_timestamp_outside_tolerance(age: int) -> None:
    body, headers = signed(SESSION_VIOLATED, at=int(time.time()) - age)
    with pytest.raises(WebhookVerificationError, match="5 minutes"):
        Webhooks(SECRET).verify(body, headers)


def test_accepts_timestamp_inside_tolerance() -> None:
    Webhooks(SECRET).verify(*signed(SESSION_VIOLATED, at=int(time.time()) - 290))


@pytest.mark.parametrize("missing", ["X-Whitecircle-Signature", "X-Whitecircle-Request-Timestamp"])
def test_rejects_missing_header(missing: str) -> None:
    body, headers = signed(SESSION_VIOLATED)
    del headers[missing]
    with pytest.raises(WebhookVerificationError, match="Missing"):
        Webhooks(SECRET).verify(body, headers)


def test_rejects_non_integer_timestamp() -> None:
    body, headers = signed(SESSION_VIOLATED)
    headers["X-Whitecircle-Request-Timestamp"] = "yesterday"
    with pytest.raises(WebhookVerificationError, match="Invalid"):
        Webhooks(SECRET).verify(body, headers)


def test_secret_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(WebhookVerificationError, match="WHITECIRCLE_WEBHOOK_SECRET"):
        Webhooks()
    monkeypatch.setenv("WHITECIRCLE_WEBHOOK_SECRET", SECRET)
    Webhooks().verify(*signed(SESSION_VIOLATED))


def test_parse_artifact_event() -> None:
    event = Webhooks.parse(json.dumps(ARTIFACT_COMPLETED))

    assert event.artifact is not None
    assert event.artifact.artifact_id == "a1b2"
    assert event.artifact.status == "completed"
    assert event.artifact.external_artifact_id == "upload-7"
    assert event.artifact.internal_session_id is None
    assert event.artifact.policies["pol-1"].flagged is True
    assert event.session is None


def test_parse_strike_action_event() -> None:
    event = Webhooks.parse(json.dumps(STRIKE_ACTION_UPDATED))

    update = event.strike_action_update
    assert update is not None
    assert (update.external_user_id, update.total_points) == ("eu-1", 16)
    assert update.action.title == "Suspend"
    assert update.action.duration == 259200
    assert update.action.expires_at is not None and update.action.expires_at.year == 2026
    assert update.old_action is not None
    assert update.old_action.expires_at is None


def test_parse_environment_event_keeps_raw_dicts() -> None:
    event = Webhooks.parse(json.dumps(ENVIRONMENT_DELETED))

    assert event.event_type == "environment.deleted"
    assert event.deployment is None
    assert event.old_deployment == {"id": "env-1"}


def test_parse_unknown_event_keeps_fields() -> None:
    event = Webhooks.parse(b'{"event_type":"something.new","foo":1}')

    assert event.event_type == "something.new"
    assert event.model_extra == {"foo": 1}


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"session":{}}'])
def test_parse_invalid_body_raises_verification_error(body: bytes) -> None:
    with pytest.raises(WebhookVerificationError, match="not a valid event") as caught:
        Webhooks.parse(body)
    assert caught.value.__cause__ is None


def test_unwrap_signed_invalid_envelope_raises_verification_error() -> None:
    body, headers = signed({"event_type": "session.violated", "session": {"internal_id": "secret-user-text"}})
    with pytest.raises(WebhookVerificationError, match=r"session\.violation: Field required") as caught:
        Webhooks(SECRET).unwrap(body, headers)
    assert caught.value.__cause__ is None
    formatted = "".join(traceback.format_exception(caught.value))
    assert "secret-user-text" not in formatted
