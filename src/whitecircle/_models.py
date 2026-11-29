from collections.abc import Iterable, Mapping
from datetime import date, datetime
from typing import Any, cast

import pydantic

from ._types import NotGiven, Omit, _Null

__all__ = ["BaseModel", "prepare_body"]


# UUIDs, enums, decimals and the like that a python-mode model dump leaves as objects.
_JSON: pydantic.TypeAdapter[Any] = pydantic.TypeAdapter(Any)


class BaseModel(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="allow", defer_build=True, populate_by_name=True)


def prepare_body(data: Mapping[str, Any]) -> dict[str, Any]:
    """Turn method arguments into JSON-ready data for a request body or query string.

    At the top level ``None`` and ``omit`` mean "not set" and are dropped. Deeper down only ``omit``
    is dropped: a ``None`` inside user data (tool arguments, metadata) is a real JSON ``null``.
    Models are dumped with ``exclude_unset``, so a field explicitly set to ``None`` is sent as ``null``,
    and their values go through the same rules (a nested naive datetime raises, a nested ``omit`` is dropped).
    ``null`` from ``_types`` sends a top-level ``null`` (clearing a field on update).
    """
    return {str(key): _prepare(value) for key, value in data.items() if value is not None and not _is_unset(value)}


def _is_unset(value: object) -> bool:
    return isinstance(value, Omit | NotGiven)


def _prepare(value: object) -> Any:
    if value is None or isinstance(value, str | int | float | bool):
        return value
    if isinstance(value, _Null):
        return None
    if isinstance(value, pydantic.BaseModel):
        return _prepare(value.model_dump(mode="python", by_alias=True, exclude_unset=True))
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError(f"datetime {value!r} has no timezone; the API needs an RFC 3339 timestamp with an offset")
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        items = cast(Mapping[object, object], value).items()
        return {str(key): _prepare(item) for key, item in items if not _is_unset(item)}
    if isinstance(value, Iterable) and not isinstance(value, bytes | bytearray):
        return [_prepare(item) for item in cast(Iterable[object], value) if not _is_unset(item)]
    return _JSON.dump_python(value, mode="json")
