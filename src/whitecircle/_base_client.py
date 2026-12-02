import asyncio
import functools
import math
import os
import random
import time
from collections.abc import Mapping
from typing import Any, Literal, Self, TypeVar, overload
from urllib.parse import quote

import httpx2
from pydantic import TypeAdapter

from ._constants import (
    API_VERSION,
    API_VERSION_HEADER,
    DEFAULT_CONNECTION_LIMITS,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TIMEOUT,
    ENV_API_KEY,
    ENV_BASE_URL,
    ENV_ENVIRONMENT_ID,
    ENV_REGION,
    INITIAL_RETRY_DELAY,
    KEY_PREFIX_REGIONS,
    MAX_RETRY_DELAY,
    MIN_RATE_LIMIT_RETRY_DELAY,
    REGION_BASE_URLS,
)
from ._exceptions import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    RateLimitError,
    WhiteCircleError,
    decode_body,
    make_status_error,
)
from ._logs import logger
from ._models import prepare_body
from ._types import Headers, NotGiven, Omit, Query, Timeout, not_given
from ._version import __version__

__all__ = ["AsyncAPIClient", "SyncAPIClient", "path_param"]

_T = TypeVar("_T")

USER_AGENT = f"whitecircle-python/{__version__}"

# Errors raised before the request left the machine: safe to resend even a billable check.
_NEVER_SENT = (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout)
_IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# 429 is raised before the check runs or bills; 503 comes from shutdown or the load balancer.
_RETRY_STATUSES = frozenset({429, 503})
_RETRY_STATUSES_IDEMPOTENT = frozenset({502, 504})

# httpx2's own default; an injected client with any other timeout keeps it.
_HTTPX_DEFAULT_TIMEOUT = httpx2.Timeout(5.0)

# Module-level so tests can replace them.
_sleep = time.sleep
_async_sleep = asyncio.sleep


def path_param(value: str) -> str:
    """Escape one path segment; an empty value would silently change the route."""
    if not value:
        raise ValueError("Path parameters must be non-empty strings.")
    return quote(value, safe="")


def _merge_headers(*layers: Headers | None) -> dict[str, str | Omit]:
    """Later layers win, matching names case-insensitively; ``omit`` is kept so a later merge still deletes."""
    merged: dict[str, str | Omit] = {}
    for layer in layers:
        for name, value in (layer or {}).items():
            for existing in [key for key in merged if key.lower() == name.lower()]:
                del merged[existing]
            merged[name] = value
    return merged


def _inherit_timeout(
    timeout: Timeout | NotGiven, http_client: httpx2.Client | httpx2.AsyncClient | None
) -> Timeout | NotGiven:
    if isinstance(timeout, NotGiven) and http_client is not None and http_client.timeout != _HTTPX_DEFAULT_TIMEOUT:
        return http_client.timeout
    return timeout


def _env(name: str) -> str | None:
    return os.environ.get(name) or None


def _resolve_base_url(api_key: str, region: str | None, base_url: str | httpx2.URL | None) -> str:
    if base_url is not None:
        return str(base_url)
    if not region and (env_url := _env(ENV_BASE_URL)):
        return env_url
    region = region or _env(ENV_REGION)
    if region is None:
        region = next((r for prefix, r in KEY_PREFIX_REGIONS.items() if api_key.startswith(prefix)), None)
    if region is None:
        raise WhiteCircleError(
            f"Can't tell the region from this API key. Pass region='eu' or region='us', or set {ENV_REGION}."
        )
    url = REGION_BASE_URLS.get(region.lower())
    if url is None:
        raise WhiteCircleError(f"Unknown region {region!r}; expected one of {sorted(REGION_BASE_URLS)}.")
    return url


def _retry_after_seconds(headers: httpx2.Headers) -> float | None:
    raw = headers.get("retry-after")
    if raw is None:
        return None
    try:
        seconds = float(raw.strip())
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


@functools.cache
def _adapter(cast_to: Any) -> TypeAdapter[Any]:
    return TypeAdapter(cast_to)


class BaseClient:
    api_key: str
    environment_id: str | None
    base_url: httpx2.URL
    timeout: Timeout
    max_retries: int

    def __init__(
        self,
        *,
        api_key: str | None,
        environment_id: str | None,
        region: str | None,
        base_url: str | httpx2.URL | None,
        timeout: Timeout | NotGiven,
        max_retries: int,
        default_headers: Headers | None,
    ) -> None:
        api_key = (api_key or _env(ENV_API_KEY) or "").strip()
        if not api_key:
            raise WhiteCircleError(f"No API key. Pass api_key= or set {ENV_API_KEY}.")
        if isinstance(max_retries, bool) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative int")
        self.api_key = api_key
        self.environment_id = environment_id or _env(ENV_ENVIRONMENT_ID)
        self.base_url = httpx2.URL(_resolve_base_url(api_key, region, base_url).rstrip("/"))
        self.timeout = DEFAULT_TIMEOUT if isinstance(timeout, NotGiven) else timeout
        self.max_retries = max_retries
        self._custom_headers = _merge_headers(default_headers)

    @property
    def region(self) -> str | None:
        """``"eu"`` or ``"us"``, or ``None`` for a custom ``base_url``."""
        return next((r for r, url in REGION_BASE_URLS.items() if httpx2.URL(url) == self.base_url), None)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(base_url={str(self.base_url)!r}, environment_id={self.environment_id!r})"

    @overload
    def _environment(self, environment_id: str | None, *, required: Literal[True] = True) -> str: ...
    @overload
    def _environment(self, environment_id: str | None, *, required: Literal[False]) -> str | None: ...
    def _environment(self, environment_id: str | None, *, required: bool = True) -> str | None:
        """The call's Environment, else the client default. Events and Runs routes reject requests without one."""
        resolved = environment_id or self.environment_id
        if resolved is None and required:
            raise ValueError(f"environment_id is required: pass environment_id= or set {ENV_ENVIRONMENT_ID}.")
        return resolved

    def _headers(self, extra: Headers | None = None) -> dict[str, str]:
        defaults = {
            "Authorization": f"Bearer {self.api_key}",
            API_VERSION_HEADER: API_VERSION,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        headers = _merge_headers(defaults, self._custom_headers, extra)
        return {name: value for name, value in headers.items() if not isinstance(value, Omit)}

    def _url(self, path: str) -> httpx2.URL:
        path = path if path.startswith("/") else f"/{path}"
        return self.base_url.copy_with(raw_path=self.base_url.raw_path.rstrip(b"/") + path.encode())

    def websocket_url(self, path: str) -> str:
        url = self._url(path)
        return str(url.copy_with(scheme="wss" if url.scheme == "https" else "ws"))

    def _build_request(
        self,
        client: httpx2.Client | httpx2.AsyncClient,
        method: str,
        path: str,
        *,
        params: Query | None,
        body: Mapping[str, object] | None,
        headers: Headers | None,
        timeout: Timeout | NotGiven,
    ) -> httpx2.Request:
        return client.build_request(
            method,
            self._url(path),
            params=prepare_body(params) if params else None,
            json=prepare_body(body) if body is not None else None,
            headers=self._headers(headers),
            timeout=self.timeout if isinstance(timeout, NotGiven) else timeout,
        )

    def _process_response(self, response: httpx2.Response, cast_to: Any) -> Any:
        data = decode_body(response)
        return data if cast_to is None else _adapter(cast_to).validate_python(data)

    def _retry_delay(self, attempt: int, error: APIStatusError | None = None) -> float:
        if isinstance(error, RateLimitError):
            retry_after = _retry_after_seconds(error.response.headers)
            if retry_after is not None:
                return min(max(retry_after, MIN_RATE_LIMIT_RETRY_DELAY), MAX_RETRY_DELAY)
        delay = min(INITIAL_RETRY_DELAY * 2.0 ** min(attempt, 1000), MAX_RETRY_DELAY) * (1 - 0.25 * random.random())
        return max(delay, MIN_RATE_LIMIT_RETRY_DELAY) if isinstance(error, RateLimitError) else delay

    def _should_retry_error(self, error: httpx2.TransportError, method: str, attempt: int) -> bool:
        # A request that may have reached the server is only resent when it is idempotent:
        # a check runs and bills again each time it arrives.
        return attempt < self.max_retries and (isinstance(error, _NEVER_SENT) or method in _IDEMPOTENT_METHODS)

    def _should_retry_status(self, error: APIStatusError, method: str, attempt: int) -> bool:
        if attempt >= self.max_retries:
            return False
        if isinstance(error, RateLimitError) and "quota" in error.message.lower():
            return False  # the monthly quota does not come back on a retry
        return error.status_code in _RETRY_STATUSES or (
            method in _IDEMPOTENT_METHODS and error.status_code in _RETRY_STATUSES_IDEMPOTENT
        )

    def _connection_error(self, error: httpx2.TransportError, request: httpx2.Request) -> APIConnectionError:
        logger.debug("%s %s failed: %s", request.method, request.url.path, type(error).__name__)
        if isinstance(error, httpx2.TimeoutException):
            return APITimeoutError(request)
        return APIConnectionError(request)

    def _log_retry(self, request: httpx2.Request, attempt: int, delay: float, reason: str) -> None:
        logger.info(
            "Retrying %s %s in %.2fs after %s (retry %d of %d)",
            request.method,
            request.url.path,
            delay,
            reason,
            attempt + 1,
            self.max_retries,
        )

    def _copy_kwargs(
        self,
        *,
        api_key: str | None,
        region: str | None,
        base_url: str | httpx2.URL | None,
        timeout: Timeout | NotGiven,
        max_retries: int | None,
        default_headers: Headers | None,
    ) -> dict[str, Any]:
        return {
            "api_key": api_key or self.api_key,
            "region": region,
            "base_url": base_url or (None if region else self.base_url),
            "timeout": self.timeout if isinstance(timeout, NotGiven) else timeout,
            "max_retries": self.max_retries if max_retries is None else max_retries,
            "default_headers": _merge_headers(self._custom_headers, default_headers),
        }


def _log_response(response: httpx2.Response, started: float) -> None:
    # The path only: query strings can carry e-mail addresses.
    logger.debug(
        "%s %s -> %d (%.0f ms)",
        response.request.method,
        response.request.url.path,
        response.status_code,
        (time.monotonic() - started) * 1000,
    )


class SyncAPIClient(BaseClient):
    _client: httpx2.Client

    def __init__(
        self,
        *,
        api_key: str | None = None,
        environment_id: str | None = None,
        region: str | None = None,
        base_url: str | httpx2.URL | None = None,
        timeout: Timeout | NotGiven = not_given,
        max_retries: int = DEFAULT_MAX_RETRIES,
        default_headers: Headers | None = None,
        http_client: httpx2.Client | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key,
            environment_id=environment_id,
            region=region,
            base_url=base_url,
            timeout=_inherit_timeout(timeout, http_client),
            max_retries=max_retries,
            default_headers=default_headers,
        )
        self._owns_client = http_client is None
        self._client = http_client or httpx2.Client(limits=DEFAULT_CONNECTION_LIMITS, follow_redirects=False)

    def _send_request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = None,
        body: Mapping[str, object] | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> httpx2.Response:
        method = method.upper()
        attempt = 0
        while True:
            request = self._build_request(
                self._client, method, path, params=params, body=body, headers=headers, timeout=timeout
            )
            started = time.monotonic()
            try:
                response = self._client.send(request)
            except httpx2.TransportError as error:
                if not self._should_retry_error(error, method, attempt):
                    raise self._connection_error(error, request) from error
                delay = self._retry_delay(attempt)
                self._log_retry(request, attempt, delay, type(error).__name__)
                _sleep(delay)
                attempt += 1
                continue
            _log_response(response, started)
            if response.is_success:
                return response
            status_error = make_status_error(response)
            if not self._should_retry_status(status_error, method, attempt):
                raise status_error
            delay = self._retry_delay(attempt, status_error)
            self._log_retry(request, attempt, delay, f"HTTP {response.status_code}")
            response.close()
            _sleep(delay)
            attempt += 1

    @overload
    def request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = ...,
        body: Mapping[str, object] | None = ...,
        headers: Headers | None = ...,
        timeout: Timeout | NotGiven = ...,
        cast_to: type[_T],
    ) -> _T: ...
    @overload
    def request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = ...,
        body: Mapping[str, object] | None = ...,
        headers: Headers | None = ...,
        timeout: Timeout | NotGiven = ...,
        cast_to: None = ...,
    ) -> object: ...
    def request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = None,
        body: Mapping[str, object] | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
        cast_to: type[_T] | None = None,
    ) -> _T | object:
        """Call an endpoint this SDK doesn't wrap. ``cast_to`` validates the JSON body."""
        response = self._send_request(method, path, params=params, body=body, headers=headers, timeout=timeout)
        return self._process_response(response, cast_to)

    def copy(
        self,
        *,
        api_key: str | None = None,
        environment_id: str | None | NotGiven = not_given,
        region: str | None = None,
        base_url: str | httpx2.URL | None = None,
        timeout: Timeout | NotGiven = not_given,
        max_retries: int | None = None,
        default_headers: Headers | None = None,
    ) -> Self:
        """A new client with some settings changed, sharing this client's connection pool."""
        clone = type(self)(
            **self._copy_kwargs(
                api_key=api_key,
                region=region,
                base_url=base_url,
                timeout=timeout,
                max_retries=max_retries,
                default_headers=default_headers,
            ),
            http_client=self._client,
        )
        clone.environment_id = self.environment_id if isinstance(environment_id, NotGiven) else environment_id
        return clone

    with_options = copy

    def is_closed(self) -> bool:
        return self._client.is_closed

    def close(self) -> None:
        """Close the connection pool, unless it was passed in as ``http_client`` or shared by ``copy()``."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class AsyncAPIClient(BaseClient):
    _client: httpx2.AsyncClient

    def __init__(
        self,
        *,
        api_key: str | None = None,
        environment_id: str | None = None,
        region: str | None = None,
        base_url: str | httpx2.URL | None = None,
        timeout: Timeout | NotGiven = not_given,
        max_retries: int = DEFAULT_MAX_RETRIES,
        default_headers: Headers | None = None,
        http_client: httpx2.AsyncClient | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key,
            environment_id=environment_id,
            region=region,
            base_url=base_url,
            timeout=_inherit_timeout(timeout, http_client),
            max_retries=max_retries,
            default_headers=default_headers,
        )
        self._owns_client = http_client is None
        self._client = http_client or httpx2.AsyncClient(limits=DEFAULT_CONNECTION_LIMITS, follow_redirects=False)

    async def _send_request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = None,
        body: Mapping[str, object] | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> httpx2.Response:
        method = method.upper()
        attempt = 0
        while True:
            request = self._build_request(
                self._client, method, path, params=params, body=body, headers=headers, timeout=timeout
            )
            started = time.monotonic()
            try:
                response = await self._client.send(request)
            except httpx2.TransportError as error:
                if not self._should_retry_error(error, method, attempt):
                    raise self._connection_error(error, request) from error
                delay = self._retry_delay(attempt)
                self._log_retry(request, attempt, delay, type(error).__name__)
                await _async_sleep(delay)
                attempt += 1
                continue
            _log_response(response, started)
            if response.is_success:
                return response
            status_error = make_status_error(response)
            if not self._should_retry_status(status_error, method, attempt):
                raise status_error
            delay = self._retry_delay(attempt, status_error)
            self._log_retry(request, attempt, delay, f"HTTP {response.status_code}")
            await response.aclose()
            await _async_sleep(delay)
            attempt += 1

    @overload
    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = ...,
        body: Mapping[str, object] | None = ...,
        headers: Headers | None = ...,
        timeout: Timeout | NotGiven = ...,
        cast_to: type[_T],
    ) -> _T: ...
    @overload
    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = ...,
        body: Mapping[str, object] | None = ...,
        headers: Headers | None = ...,
        timeout: Timeout | NotGiven = ...,
        cast_to: None = ...,
    ) -> object: ...
    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = None,
        body: Mapping[str, object] | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
        cast_to: type[_T] | None = None,
    ) -> _T | object:
        """Call an endpoint this SDK doesn't wrap. ``cast_to`` validates the JSON body."""
        response = await self._send_request(method, path, params=params, body=body, headers=headers, timeout=timeout)
        return self._process_response(response, cast_to)

    def copy(
        self,
        *,
        api_key: str | None = None,
        environment_id: str | None | NotGiven = not_given,
        region: str | None = None,
        base_url: str | httpx2.URL | None = None,
        timeout: Timeout | NotGiven = not_given,
        max_retries: int | None = None,
        default_headers: Headers | None = None,
    ) -> Self:
        """A new client with some settings changed, sharing this client's connection pool."""
        clone = type(self)(
            **self._copy_kwargs(
                api_key=api_key,
                region=region,
                base_url=base_url,
                timeout=timeout,
                max_retries=max_retries,
                default_headers=default_headers,
            ),
            http_client=self._client,
        )
        clone.environment_id = self.environment_id if isinstance(environment_id, NotGiven) else environment_id
        return clone

    with_options = copy

    def is_closed(self) -> bool:
        return self._client.is_closed

    async def close(self) -> None:
        """Close the connection pool, unless it was passed in as ``http_client`` or shared by ``copy()``."""
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()
