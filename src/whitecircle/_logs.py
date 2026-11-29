import logging
import os
from collections.abc import Mapping
from typing import cast

from ._constants import ENV_LOG
from ._exceptions import SENSITIVE_HEADERS

__all__ = ["SensitiveHeadersFilter", "logger", "setup_logging"]

logger = logging.getLogger("whitecircle")
logger.addHandler(logging.NullHandler())

_LEVELS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}


class SensitiveHeadersFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, Mapping) and isinstance(headers := args.get("headers"), Mapping):
            items = cast(Mapping[object, object], headers).items()
            redacted = {
                name: "<redacted>" if str(name).lower() in SENSITIVE_HEADERS else value for name, value in items
            }
            record.args = {**args, "headers": redacted}
        return True


def setup_logging() -> None:
    """Apply ``WHITECIRCLE_LOG`` to the SDK logger. Handlers and formatting stay the application's job."""
    if not any(isinstance(f, SensitiveHeadersFilter) for f in logger.filters):
        logger.addFilter(SensitiveHeadersFilter())
    level = _LEVELS.get(os.environ.get(ENV_LOG, "").lower())
    if level is not None:
        logger.setLevel(level)
