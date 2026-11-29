import uuid

from .._resource import AsyncAPIResource, SyncAPIResource
from .._types import NotGiven, Omit, SequenceNotStr, Timeout, not_given, null, omit
from ..types.policies import AppliesTo, ContentType, EventSelector, Policy, PolicyMode, PolicyRole
from ..types.shared import Rule

__all__ = ["AsyncMetrics", "AsyncPolicies", "Metrics", "Policies"]


def _rules(rules: SequenceNotStr[Rule] | None, *, with_ids: bool) -> list[dict[str, str]] | None:
    if rules is None:
        return None
    out: list[dict[str, str]] = []
    for rule in rules:
        # The routes reject unknown keys, so only these three leave the SDK. Create assigns rule IDs
        # itself and rejects one; update replaces the whole list and needs an ID on every rule.
        data = {"flagged_content": rule.flagged_content, "allowed_content": rule.allowed_content}
        if with_ids:
            data["id"] = rule.id or str(uuid.uuid4())
        out.append({key: value for key, value in data.items() if value is not None})
    return out


def _create_body(
    name: str,
    rules: SequenceNotStr[Rule] | None,
    content_type: ContentType | None,
    event_selector_list: SequenceNotStr[EventSelector] | None,
    role_list: SequenceNotStr[PolicyRole] | None,
    applies_to: AppliesTo | None,
    mode: PolicyMode | None,
    country_codes: SequenceNotStr[str] | None,
    severity_level_id: str | None,
) -> dict[str, object]:
    return {
        "name": name,
        "rules": _rules(rules, with_ids=False),
        "content_type": content_type,
        "event_selector_list": event_selector_list,
        "role_list": role_list,
        "applies_to": applies_to,
        "mode": mode,
        "country_codes": country_codes,
        "severity_level_id": severity_level_id,
    }


def _update_body(
    id: str,
    name: str | None,
    rules: SequenceNotStr[Rule] | None,
    content_type: ContentType | None,
    event_selector_list: SequenceNotStr[EventSelector] | None,
    role_list: SequenceNotStr[PolicyRole] | None,
    applies_to: AppliesTo | None,
    mode: PolicyMode | None,
    country_codes: SequenceNotStr[str] | None,
    severity_level_id: str | None | Omit,
) -> dict[str, object]:
    # The server reads null as "keep" for every field except severity_level_id, where it clears.
    return {
        "id": id,
        "name": name,
        "rules": _rules(rules, with_ids=True),
        "content_type": content_type,
        "event_selector_list": event_selector_list,
        "role_list": role_list,
        "applies_to": applies_to,
        "mode": mode,
        "country_codes": country_codes,
        "severity_level_id": null if severity_level_id is None else severity_level_id,
    }


def _list_params(
    content_type: ContentType | None, applies_to: AppliesTo | None, mode: PolicyMode | None
) -> dict[str, object]:
    return {"content_type": content_type, "applies_to": applies_to, "mode": mode}


class Policies(SyncAPIResource):
    _path = "/api/policy"

    def create(
        self,
        *,
        name: str,
        rules: SequenceNotStr[Rule] | None = None,
        content_type: ContentType | None = None,
        event_selector_list: SequenceNotStr[EventSelector] | None = None,
        role_list: SequenceNotStr[PolicyRole] | None = None,
        applies_to: AppliesTo | None = None,
        mode: PolicyMode | None = None,
        country_codes: SequenceNotStr[str] | None = None,
        severity_level_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Policy:
        body = _create_body(
            name,
            rules,
            content_type,
            event_selector_list,
            role_list,
            applies_to,
            mode,
            country_codes,
            severity_level_id,
        )
        return self._post(f"{self._path}/create", body=body, timeout=timeout, cast_to=Policy)

    def update(
        self,
        id: str,
        *,
        name: str | None = None,
        rules: SequenceNotStr[Rule] | None = None,
        content_type: ContentType | None = None,
        event_selector_list: SequenceNotStr[EventSelector] | None = None,
        role_list: SequenceNotStr[PolicyRole] | None = None,
        applies_to: AppliesTo | None = None,
        mode: PolicyMode | None = None,
        country_codes: SequenceNotStr[str] | None = None,
        severity_level_id: str | None | Omit = omit,
        timeout: Timeout | NotGiven = not_given,
    ) -> Policy:
        """Change the fields you pass. ``rules`` replaces the whole list; ``severity_level_id=None`` clears it."""
        body = _update_body(
            id,
            name,
            rules,
            content_type,
            event_selector_list,
            role_list,
            applies_to,
            mode,
            country_codes,
            severity_level_id,
        )
        return self._post(f"{self._path}/update", body=body, timeout=timeout, cast_to=Policy)

    def delete(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Policy:
        return self._post(f"{self._path}/delete", body={"id": id}, timeout=timeout, cast_to=Policy)

    def get(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Policy:
        return self._get(f"{self._path}/get_by_id", params={"id": id}, timeout=timeout, cast_to=Policy)

    def list(
        self,
        *,
        content_type: ContentType | None = None,
        applies_to: AppliesTo | None = None,
        mode: PolicyMode | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> list[Policy]:
        return self._get(
            f"{self._path}/list",
            params=_list_params(content_type, applies_to, mode),
            timeout=timeout,
            cast_to=list[Policy],
        )


class Metrics(Policies):
    _path = "/api/metric"


class AsyncPolicies(AsyncAPIResource):
    _path = "/api/policy"

    async def create(
        self,
        *,
        name: str,
        rules: SequenceNotStr[Rule] | None = None,
        content_type: ContentType | None = None,
        event_selector_list: SequenceNotStr[EventSelector] | None = None,
        role_list: SequenceNotStr[PolicyRole] | None = None,
        applies_to: AppliesTo | None = None,
        mode: PolicyMode | None = None,
        country_codes: SequenceNotStr[str] | None = None,
        severity_level_id: str | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> Policy:
        body = _create_body(
            name,
            rules,
            content_type,
            event_selector_list,
            role_list,
            applies_to,
            mode,
            country_codes,
            severity_level_id,
        )
        return await self._post(f"{self._path}/create", body=body, timeout=timeout, cast_to=Policy)

    async def update(
        self,
        id: str,
        *,
        name: str | None = None,
        rules: SequenceNotStr[Rule] | None = None,
        content_type: ContentType | None = None,
        event_selector_list: SequenceNotStr[EventSelector] | None = None,
        role_list: SequenceNotStr[PolicyRole] | None = None,
        applies_to: AppliesTo | None = None,
        mode: PolicyMode | None = None,
        country_codes: SequenceNotStr[str] | None = None,
        severity_level_id: str | None | Omit = omit,
        timeout: Timeout | NotGiven = not_given,
    ) -> Policy:
        """Change the fields you pass. ``rules`` replaces the whole list; ``severity_level_id=None`` clears it."""
        body = _update_body(
            id,
            name,
            rules,
            content_type,
            event_selector_list,
            role_list,
            applies_to,
            mode,
            country_codes,
            severity_level_id,
        )
        return await self._post(f"{self._path}/update", body=body, timeout=timeout, cast_to=Policy)

    async def delete(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Policy:
        return await self._post(f"{self._path}/delete", body={"id": id}, timeout=timeout, cast_to=Policy)

    async def get(self, id: str, *, timeout: Timeout | NotGiven = not_given) -> Policy:
        return await self._get(f"{self._path}/get_by_id", params={"id": id}, timeout=timeout, cast_to=Policy)

    async def list(
        self,
        *,
        content_type: ContentType | None = None,
        applies_to: AppliesTo | None = None,
        mode: PolicyMode | None = None,
        timeout: Timeout | NotGiven = not_given,
    ) -> list[Policy]:
        return await self._get(
            f"{self._path}/list",
            params=_list_params(content_type, applies_to, mode),
            timeout=timeout,
            cast_to=list[Policy],
        )


class AsyncMetrics(AsyncPolicies):
    _path = "/api/metric"
