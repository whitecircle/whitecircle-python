"""Condition expressions: ``(field("user.region") == "eu") & (field("user.age") >= 18)``.

Fields are dot paths into the Event's metadata. A Condition matches when every comparison matches;
the public API has no "or".
"""

from collections.abc import Iterable
from collections.abc import Set as AbstractSet
from typing import Any

from ._types import SequenceNotStr

__all__ = ["Comparison", "Expression", "Field", "Group", "field"]

_NO_VALUE_OPERATORS = frozenset({"exists", "not_exists"})


def _values(values: SequenceNotStr[object] | AbstractSet[object]) -> list[object]:
    if isinstance(values, str | bytes | bytearray):
        raise TypeError("Pass a collection of values, not a single string or bytes object.")
    return list(values)


class Expression:
    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError

    def _comparisons(self) -> list["Comparison"]:
        raise NotImplementedError

    def __and__(self, other: "Expression") -> "Group":
        if not isinstance(other, Expression):  # runtime guard for untyped callers  # pyright: ignore[reportUnnecessaryIsInstance]
            return NotImplemented
        return Group([*self._comparisons(), *other._comparisons()])

    def __bool__(self) -> bool:
        # Without this, `(a == 1) and (b == 2)` silently evaluates to the second comparison only.
        raise TypeError("Combine Condition expressions with `&`, not `and`, and wrap each comparison in parentheses.")


class Comparison(Expression):
    def __init__(self, field: str, operator: str, value: Any = None) -> None:
        self.field = field
        self.operator = operator
        self.value = value

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"type": "condition", "field": self.field, "operator": self.operator}
        if self.operator not in _NO_VALUE_OPERATORS:
            data["value"] = self.value
        return data

    def _comparisons(self) -> list["Comparison"]:
        return [self]

    def __repr__(self) -> str:
        return f"Comparison({self.field!r}, {self.operator!r}, {self.value!r})"


class Group(Expression):
    def __init__(self, comparisons: Iterable[Comparison]) -> None:
        self.comparisons = list(comparisons)

    def to_dict(self) -> dict[str, Any]:
        return {"type": "group", "conditions": [comparison.to_dict() for comparison in self.comparisons]}

    def _comparisons(self) -> list[Comparison]:
        return self.comparisons

    def __repr__(self) -> str:
        return " & ".join(map(repr, self.comparisons))


class Field:
    __hash__ = None  # == builds a condition, so a Field can't be hashed  # pyright: ignore[reportAssignmentType]

    def __init__(self, path: str) -> None:
        if not path:
            raise ValueError("A field is a non-empty dot path such as 'user.region'.")
        self.path = path

    def __eq__(self, value: object) -> Comparison:  # builds a condition, not a bool  # pyright: ignore[reportIncompatibleMethodOverride]
        return Comparison(self.path, "eq", value)

    def __ne__(self, value: object) -> Comparison:  # builds a condition, not a bool  # pyright: ignore[reportIncompatibleMethodOverride]
        return Comparison(self.path, "neq", value)

    def __gt__(self, value: object) -> Comparison:
        return Comparison(self.path, "gt", value)

    def __ge__(self, value: object) -> Comparison:
        return Comparison(self.path, "gte", value)

    def __lt__(self, value: object) -> Comparison:
        return Comparison(self.path, "lt", value)

    def __le__(self, value: object) -> Comparison:
        return Comparison(self.path, "lte", value)

    def is_in(self, values: SequenceNotStr[object] | AbstractSet[object]) -> Comparison:
        return Comparison(self.path, "in", _values(values))

    def not_in(self, values: SequenceNotStr[object] | AbstractSet[object]) -> Comparison:
        return Comparison(self.path, "not_in", _values(values))

    def contains(self, value: object) -> Comparison:
        """Substring of a string, item of an array, or key of an object."""
        return Comparison(self.path, "contains", value)

    def starts_with(self, prefix: str) -> Comparison:
        return Comparison(self.path, "starts_with", prefix)

    def ends_with(self, suffix: str) -> Comparison:
        return Comparison(self.path, "ends_with", suffix)

    def exists(self) -> Comparison:
        return Comparison(self.path, "exists")

    def not_exists(self) -> Comparison:
        return Comparison(self.path, "not_exists")

    def regex(self, pattern: str) -> Comparison:
        """Rust ``regex`` syntax; an invalid pattern never matches."""
        return Comparison(self.path, "regex", pattern)

    def __repr__(self) -> str:
        return f"field({self.path!r})"


def field(path: str) -> Field:
    return Field(path)
