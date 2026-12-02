import json
from copy import copy
from typing import TYPE_CHECKING, Any, cast

import httpx2

if TYPE_CHECKING:
    from .types.events import EventsRateLimit

__all__ = [
    "APIConnectionError",
    "APIError",
    "APIStatusError",
    "APITimeoutError",
    "AuthenticationError",
    "BadRequestError",
    "ConflictError",
    "InternalServerError",
    "NotFoundError",
    "PaymentRequiredError",
    "PermissionDeniedError",
    "RateLimitError",
    "StreamClosedError",
    "StreamError",
    "UnprocessableEntityError",
    "WebhookVerificationError",
    "WhiteCircleError",
]

SENSITIVE_HEADERS = frozenset({"authorization"})


class WhiteCircleError(Exception):
    def __reduce__(self) -> tuple[Any, ...]:
        # Subclass __init__ signatures differ from Exception's, so rebuild from __dict__ instead.
        return _rebuild, (self.__class__, self.args), self.__dict__


def _rebuild(cls: type[WhiteCircleError], args: tuple[Any, ...]) -> WhiteCircleError:
    error = cls.__new__(cls)
    error.args = args
    return error


def _redacted_request(request: httpx2.Request) -> httpx2.Request:
    if not any(name in request.headers for name in SENSITIVE_HEADERS):
        return request
    safe = copy(request)
    safe.stream = request.stream
    safe.extensions = request.extensions.copy()
    safe.headers = request.headers.copy()
    for name in SENSITIVE_HEADERS:
        safe.headers.pop(name, None)
    return safe


def _redacted_response(response: httpx2.Response, request: httpx2.Request) -> httpx2.Response:
    if response.request is request and not response.history and response.next_request is None:
        return response
    # Redirect hops and the unfollowed next_request carry the same Authorization header.
    history: list[httpx2.Response] = []
    for hop in [*response.history, response]:
        safe = copy(hop)
        safe.extensions = hop.extensions.copy()
        safe.request = request if hop is response else _redacted_request(hop.request)
        if hop.next_request is not None:
            safe.next_request = _redacted_request(hop.next_request)
        safe.history = history.copy()
        history.append(safe)
    return history[-1]


class APIError(WhiteCircleError):
    """A request to the API failed. ``request`` never carries the ``Authorization`` header."""

    message: str
    request: httpx2.Request
    body: object | None
    """The decoded JSON body, the raw text when it isn't JSON, or ``None`` without a response."""

    def __init__(self, message: str, request: httpx2.Request, *, body: object | None) -> None:
        super().__init__(message)
        self.message = message
        self.request = _redacted_request(request)
        self.body = body


class APIConnectionError(APIError):
    def __init__(self, request: httpx2.Request, *, message: str = "Connection error.") -> None:
        super().__init__(message, request, body=None)


class APITimeoutError(APIConnectionError):
    def __init__(self, request: httpx2.Request) -> None:
        super().__init__(request, message="Request timed out.")


class APIStatusError(APIError):
    response: httpx2.Response
    status_code: int

    def __init__(self, message: str, *, response: httpx2.Response, body: object | None) -> None:
        super().__init__(message, response.request, body=body)
        self.response = _redacted_response(response, self.request)
        self.status_code = response.status_code

    def __str__(self) -> str:
        return f"{self.status_code}: {self.message}"

    @property
    def rate_limit(self) -> "EventsRateLimit | None":
        """Per-second Event limiter state from ``x-ratelimit-events-*`` headers, or ``None`` when absent."""
        from .types.events import _parse_events_rate_limit

        return _parse_events_rate_limit(self.response.headers)


class BadRequestError(APIStatusError):
    pass


class AuthenticationError(APIStatusError):
    pass


class PaymentRequiredError(APIStatusError):
    """Out of credits."""


class PermissionDeniedError(APIStatusError):
    pass


class NotFoundError(APIStatusError):
    pass


class ConflictError(APIStatusError):
    pass


class UnprocessableEntityError(APIStatusError):
    pass


class RateLimitError(APIStatusError):
    pass


class InternalServerError(APIStatusError):
    pass


class StreamError(WhiteCircleError):
    """The stream ended with an ``error`` message. Branch on ``code``; the message text may change."""

    RETRYABLE_CODES = frozenset({"capacity", "server_shutdown", "processing_failed", "rate_limited"})

    code: str
    message: str | None

    def __init__(self, code: str, message: str | None = None) -> None:
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code
        self.message = message

    @property
    def retryable(self) -> bool:
        """Whether opening a new stream for the whole reply may succeed."""
        return self.code in self.RETRYABLE_CODES


class StreamClosedError(WhiteCircleError):
    """The connection closed without ``completed`` or ``error``. Unreleased text was not checked."""

    close_code: int | None

    def __init__(self, message: str = "The stream closed without a result.", *, close_code: int | None = None) -> None:
        super().__init__(message)
        self.close_code = close_code


class WebhookVerificationError(WhiteCircleError):
    pass


_STATUS_ERRORS: dict[int, type[APIStatusError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    402: PaymentRequiredError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    422: UnprocessableEntityError,
    429: RateLimitError,
}


def decode_body(response: httpx2.Response) -> object | None:
    """JSON when the response says so, else the text; ``None`` for an empty body.

    Version, body-parse and routing errors come back as ``text/plain``, everything else as JSON.
    """
    if not response.content:
        return None
    if "json" in response.headers.get("content-type", "").lower():
        try:
            return json.loads(response.content)
        except ValueError:
            pass
    return response.text


def error_message(body: object | None, response: httpx2.Response) -> str:
    if isinstance(body, dict):
        message = cast(dict[str, object], body).get("error")
        if isinstance(message, str) and message:
            return message
    if isinstance(body, str) and body.strip():
        return body.strip()
    return response.reason_phrase or f"HTTP {response.status_code}"


def make_status_error(response: httpx2.Response) -> APIStatusError:
    body = decode_body(response)
    error_class = _STATUS_ERRORS.get(response.status_code)
    if error_class is None:
        error_class = InternalServerError if response.status_code >= 500 else APIStatusError
    return error_class(error_message(body, response), response=response, body=body)
