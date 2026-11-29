from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Literal, Protocol, SupportsIndex, TypeVar, overload

import httpx2

__all__ = [
    "Body",
    "Headers",
    "NotGiven",
    "Omit",
    "Query",
    "SequenceNotStr",
    "Timeout",
    "not_given",
    "omit",
]


class Omit:
    """Leave a parameter out of the request, or remove a default header: ``headers={"Accept": omit}``."""

    def __bool__(self) -> Literal[False]:
        return False

    def __repr__(self) -> str:
        return "omit"


omit = Omit()


class NotGiven:
    """For arguments where ``None`` is a real value (``timeout=None`` disables the timeout)."""

    def __bool__(self) -> Literal[False]:
        return False

    def __repr__(self) -> str:
        return "not_given"


not_given = NotGiven()


class _Null:
    """Internal: send JSON ``null`` for a top-level body field, where ``None`` would mean "not set"."""

    def __repr__(self) -> str:
        return "null"


null = _Null()

Timeout = float | httpx2.Timeout | None
Headers = Mapping[str, str | Omit]
Query = Mapping[str, object]
Body = object

_T_co = TypeVar("_T_co", covariant=True)

if TYPE_CHECKING:
    # A str is a Sequence[str]; this protocol rejects it so `ids="abc"` fails type checking.
    class SequenceNotStr(Protocol[_T_co]):
        @overload
        def __getitem__(self, index: SupportsIndex, /) -> _T_co: ...
        @overload
        def __getitem__(self, index: slice, /) -> Sequence[_T_co]: ...
        def __contains__(self, value: object, /) -> bool: ...
        def __len__(self) -> int: ...
        def __iter__(self) -> Iterator[_T_co]: ...
        def __reversed__(self) -> Iterator[_T_co]: ...
else:
    SequenceNotStr = Sequence
