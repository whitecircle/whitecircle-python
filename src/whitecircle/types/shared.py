from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Literal, Self, TypeAlias

from .._models import BaseModel

__all__ = [
    "EnabledByCondition",
    "InlinePolicy",
    "PolicyResult",
    "PolicyResults",
    "Role",
    "Rule",
    "ViolationSource",
]

Role: TypeAlias = Literal["user", "assistant", "system", "developer", "tool"]
ViolationSource: TypeAlias = Literal["text", "image"]


class EnabledByCondition(BaseModel):
    id: str
    name: str


class PolicyResult(BaseModel):
    flagged: bool
    name: str
    enabled_by_conditions: list[EnabledByCondition] | None = None
    """The Conditions that selected this Policy; ``None`` when none was involved."""
    shadow: bool = False
    """Set only on shadow-mode results requested with ``include_shadow``; they never affect ``flagged``."""


PolicyResults: TypeAlias = dict[str, PolicyResult]


def _given(**values: Any) -> dict[str, Any]:
    # Request models send every field that was set, so constructors pass only the ones given.
    return {key: value for key, value in values.items() if value is not None}


class PolicyResultsMixin:
    if TYPE_CHECKING:
        policies: Any  # Any lets each result declare its own field type (pyright forbids narrowing a mutable one)

    @property
    def checked(self) -> bool:
        """Whether a production Policy ran. ``flagged`` alone cannot tell "passed" from "nothing selected"."""
        return any(not result.shadow for result in self._policy_results().values())

    @property
    def flagged_policies(self) -> PolicyResults:
        """The production Policies this content violated, keyed by Policy ID."""
        results = self._policy_results()
        return {id: result for id, result in results.items() if result.flagged and not result.shadow}

    def _policy_results(self) -> Mapping[str, PolicyResult]:
        return self.policies or {}


class Rule(BaseModel):
    """Content a Policy flags or allows. Rules returned by the API carry the ``id`` a Policy update needs."""

    id: str | None = None
    flagged_content: str | None = None
    allowed_content: str | None = None

    @classmethod
    def flag(cls, text: str, *, id: str | None = None) -> Self:
        return cls(flagged_content=text, **_given(id=id))

    @classmethod
    def allow(cls, text: str, *, id: str | None = None) -> Self:
        return cls(allowed_content=text, **_given(id=id))


class InlinePolicy(BaseModel):
    """A Policy sent with a check request, run in addition to the ones Conditions select.

    With ``rules`` it is a definition; changed rules for the same ``external_id`` add a revision.
    ``InlinePolicy.ref(external_id)`` runs the current revision without resending the rules.
    """

    external_id: str | None = None
    name: str | None = None
    rules: list[Rule] | None = None

    @classmethod
    def ref(cls, external_id: str) -> Self:
        return cls(external_id=external_id)
