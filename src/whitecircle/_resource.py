from collections.abc import Mapping
from typing import TYPE_CHECKING, TypeVar

from ._types import Headers, NotGiven, Query, Timeout, not_given

if TYPE_CHECKING:
    from ._client import AsyncWhiteCircle, WhiteCircle

__all__ = ["AsyncAPIResource", "SyncAPIResource"]

_T = TypeVar("_T")


class SyncAPIResource:
    _client: "WhiteCircle"

    def __init__(self, client: "WhiteCircle") -> None:
        self._client = client

    def _get(
        self,
        path: str,
        *,
        params: Query | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
        cast_to: type[_T],
    ) -> _T:
        return self._client.request("GET", path, params=params, headers=headers, timeout=timeout, cast_to=cast_to)

    def _post(
        self,
        path: str,
        *,
        body: Mapping[str, object] | None = None,
        params: Query | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
        cast_to: type[_T],
    ) -> _T:
        return self._client.request(
            "POST", path, params=params, body=body, headers=headers, timeout=timeout, cast_to=cast_to
        )


class AsyncAPIResource:
    _client: "AsyncWhiteCircle"

    def __init__(self, client: "AsyncWhiteCircle") -> None:
        self._client = client

    async def _get(
        self,
        path: str,
        *,
        params: Query | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
        cast_to: type[_T],
    ) -> _T:
        return await self._client.request("GET", path, params=params, headers=headers, timeout=timeout, cast_to=cast_to)

    async def _post(
        self,
        path: str,
        *,
        body: Mapping[str, object] | None = None,
        params: Query | None = None,
        headers: Headers | None = None,
        timeout: Timeout | NotGiven = not_given,
        cast_to: type[_T],
    ) -> _T:
        return await self._client.request(
            "POST", path, params=params, body=body, headers=headers, timeout=timeout, cast_to=cast_to
        )
