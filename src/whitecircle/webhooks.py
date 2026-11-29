import hashlib
import hmac
import os
import time
from collections.abc import Mapping

import pydantic

from ._constants import ENV_WEBHOOK_SECRET
from ._exceptions import WebhookVerificationError
from .types.webhooks import WebhookEvent

__all__ = ["Webhooks"]

_SIGNATURE_HEADER = "x-whitecircle-signature"
_TIMESTAMP_HEADER = "x-whitecircle-request-timestamp"
_TOLERANCE_SECONDS = 5 * 60


def _header(headers: Mapping[str, str], name: str) -> str | None:
    return next((value for key, value in headers.items() if key.lower() == name), None)


class Webhooks:
    """Verify with the raw request body: re-serialized JSON no longer matches the signature."""

    def __init__(self, secret: str | None = None) -> None:
        secret = secret or os.environ.get(ENV_WEBHOOK_SECRET)
        if not secret:
            raise WebhookVerificationError(f"No webhook signing secret: pass secret= or set {ENV_WEBHOOK_SECRET}")
        self._secret = secret.encode()

    def sign(self, body: bytes, timestamp: int | str) -> str:
        message = f"v0:{timestamp}:".encode() + body
        return "v0=" + hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def verify(self, body: bytes, headers: Mapping[str, str]) -> None:
        signature = _header(headers, _SIGNATURE_HEADER)
        timestamp = _header(headers, _TIMESTAMP_HEADER)
        if signature is None or timestamp is None:
            raise WebhookVerificationError("Missing X-Whitecircle-Signature or X-Whitecircle-Request-Timestamp header")
        try:
            signed_at = int(timestamp)
        except ValueError:
            raise WebhookVerificationError(f"Invalid X-Whitecircle-Request-Timestamp: {timestamp!r}") from None
        if abs(time.time() - signed_at) > _TOLERANCE_SECONDS:
            raise WebhookVerificationError("Webhook timestamp is more than 5 minutes off; possible replay")
        if not hmac.compare_digest(self.sign(body, timestamp), signature):
            raise WebhookVerificationError("Webhook signature does not match")

    def unwrap(self, body: bytes, headers: Mapping[str, str]) -> WebhookEvent:
        self.verify(body, headers)
        return self.parse(body)

    @staticmethod
    def parse(body: bytes | str) -> WebhookEvent:
        """Parse without verifying."""
        try:
            return WebhookEvent.model_validate_json(body)
        except pydantic.ValidationError as error:
            # Locations and reasons only: the body may carry user content.
            problems = "; ".join(
                f"{'.'.join(map(str, problem['loc'])) or 'body'}: {problem['msg']}"
                for problem in error.errors(include_input=False, include_url=False)
            )
            raise WebhookVerificationError(f"Webhook body is not a valid event: {problems}") from error
