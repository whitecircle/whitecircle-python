from . import types
from ._client import AsyncWhiteCircle, WhiteCircle
from ._exceptions import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    InternalServerError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    RateLimitError,
    StreamClosedError,
    StreamError,
    UnprocessableEntityError,
    WebhookVerificationError,
    WhiteCircleError,
)
from ._logs import setup_logging
from ._types import NotGiven, Omit, not_given, omit
from ._version import __version__
from .expressions import field
from .types import ArtifactContent, Event, EventLink, EventSelector, InlinePolicy, Rule
from .webhooks import Webhooks

__all__ = [
    "APIConnectionError",
    "APIError",
    "APIStatusError",
    "APITimeoutError",
    "ArtifactContent",
    "AsyncWhiteCircle",
    "AuthenticationError",
    "BadRequestError",
    "ConflictError",
    "Event",
    "EventLink",
    "EventSelector",
    "InlinePolicy",
    "InternalServerError",
    "NotFoundError",
    "NotGiven",
    "Omit",
    "PaymentRequiredError",
    "PermissionDeniedError",
    "RateLimitError",
    "Rule",
    "StreamClosedError",
    "StreamError",
    "UnprocessableEntityError",
    "WebhookVerificationError",
    "Webhooks",
    "WhiteCircle",
    "WhiteCircleError",
    "__version__",
    "field",
    "not_given",
    "omit",
    "types",
]

setup_logging()


def _export_from_package() -> None:
    # Show `whitecircle.NotFoundError` in tracebacks, not `whitecircle._exceptions.NotFoundError`.
    for name in __all__:
        obj = globals()[name]
        if isinstance(obj, type) and obj.__module__.startswith("whitecircle._"):
            obj.__module__ = "whitecircle"


_export_from_package()
