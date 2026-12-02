# AGENTS.md

Guidance for coding agents and contributors working in `whitecircle-python`. `CLAUDE.md` is a one-line stub that imports this file, so this is the only copy.

## Repository scope

`whitecircle-python` is the official Python SDK (`whitecircle` on PyPI) for the White Circle HTTP and WebSocket API. It is written by hand, not generated. The backend lives in `core-platform` (`services/api`). When the SDK and the public docs disagree, the backend code and `openapi.json` win.

```text
src/whitecircle/
  _constants.py       API version, region URLs, key-prefix map, timeouts, retry delays, env var names
  _types.py           omit / not_given sentinels, internal null, Headers, Query, Timeout
  _models.py          BaseModel (extra="allow") and prepare_body()
  _exceptions.py      WhiteCircleError > APIError > APIStatusError (one class per status), APIConnectionError
  _logs.py            the "whitecircle" logger, WHITECIRCLE_LOG, header redaction
  _base_client.py     config, headers, URLs, retry policy, error mapping, request(), with_options()
  _resource.py        SyncAPIResource / AsyncAPIResource with _get and _post
  _client.py          WhiteCircle / AsyncWhiteCircle with lazy resources
  resources/          one module per API area: events, runs, artifacts, policies (+ metrics), conditions, users, billing
  types/              pydantic models per area, re-exported from types/__init__.py
  lib/streaming.py    WebSocket Event streaming
  webhooks.py         HMAC verification and envelope parsing
  expressions.py      field() Condition builder
tests/                pytest; conftest.py has MockAPI on httpx2.MockTransport
examples/             runnable scripts, no secrets
docs/                 cookbook: task-by-task recipes for agents and users
```

The `_*.py` modules are the foundation. Change them only together with the maintainer who owns them.

- `docs/` is the cookbook that onboards agents and users. It must stay accurate to the SDK: every snippet must run against the current API. A change to the public API updates the affected `docs/` pages and the README in the same change.
- Out of scope: the legacy Sessions and `/api/protect/*` routes. Link to https://whitecircle.com/docs instead of copying endpoint tables.

## Development rules

- **Tooling:** uv. `uv sync` builds `.venv` from `uv.lock`, and everything runs with `uv run`. Change dependencies with `uv add` or `uv lock` and commit `uv.lock`. The build backend is `uv_build`. Do not use pip, Poetry or Makefile wrappers.
- **Dependencies:** the runtime deps are `httpx2[ws]`, `pydantic` v2 and `wsproto`, nothing else. Ask before adding a runtime dependency.
- **Python:** `requires-python = ">=3.11"`, and CI tests 3.11–3.14 on Ubuntu. Use modern syntax (`X | None`, `list[str]`).
- **Lint and types:** Ruff (pinned version, line length 120) lints and formats. Pyright runs in `strict` mode with `reportUnnecessaryTypeIgnoreComment = "error"`. Every `# noqa`, `# type: ignore` or `# pyright: ignore` needs a rule code, and a reason when it is not obvious.
- **Tests:** pytest with pytest-asyncio (`asyncio_mode = "auto"`; warnings are errors). Tests never touch the network or need a real key, except the opt-in `tests/live/` suite (marker `live`; see CONTRIBUTING.md). Use the fixtures in `tests/conftest.py`:
  - `client` / `async_client`: real clients on `httpx2.MockTransport`.
  - `api`: the `MockAPI`. Queue replies with `api.json(status, body)` or `api.reply(...)`, then read `api.requests`, `api.last` and `api.last_json()`. An unexpected request fails the test.
  - `sleeps`: records the retry delays without waiting.
  - `without_ambient_environment`: strips the `WHITECIRCLE_*` env vars.

  Assert what the SDK sends (method, path, query, body), not only what it parses, and cover the sync and async clients. Use fake keys (`wceu-test-key`, `wc-test`). Build webhook fixtures from the real nested `WebhookEventData` envelope. For WebSocket tests of the async client, use `httpx2.websockets.ASGIWebSocketTransport` with a small ASGI app. For the sync client, use a transport that serves a fake server over `socket.socketpair()` on a background thread (see `tests/test_streaming.py`). Do not use respx or pytest-httpx2.
- **Before reporting work done:**

  ```sh
  uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest
  uv build --no-sources   # when packaging or metadata changed
  ```

- **Comments:** comment only a non-obvious why. No comments that restate the code, no docstrings that repeat the name, no provenance notes, no section banners.
- **Delete over add:** no helper, alias or convenience property without a caller. `client.request()` is the escape hatch for anything not wrapped. The single exception is `with_options` and `copy`: they are a deliberate pair on both clients, as in openai-python, and the no-alias rule does not apply to them.

## Writing a resource method

- Write the signature twice, once on the sync class and once on the async class, so the type checker sees both. Each body is one `self._get` / `self._post` call. Any logic goes in a shared pure helper at module level, never duplicated.
- Paths are literal strings. The one exception is `Metrics`, which subclasses `Policies` and builds its paths from a `_path` prefix (`/api/metric` vs `/api/policy`) because the two routes are identical. Path segments go through `path_param(value)`. `cast_to` takes a model or `list[Model]`.
- Optional parameters default to `None`. `prepare_body` drops top-level `None` and `omit`, but keeps a nested `None` as JSON null. Use `omit` only where `None` means something. To clear a field (policy `severity_level_id`), send `_types.null`.
- Never send the deprecated `deployment_id`.
- Models use `extra="allow"`, so new server fields never break parsing.

## API rules

- **One version:** every request, including the WebSocket upgrade, sends `whitecircle-version: 2026-06-01` from `_constants.py`. No version negotiation, no per-call override, no dual-shape parsing. A new API version is a deliberate SDK release.
- **Auth and host:** send `Authorization: Bearer <key>`. The host comes from the first that is set, in this order:
  1. the `base_url` argument;
  2. the `region` argument;
  3. `WHITECIRCLE_BASE_URL`;
  4. `WHITECIRCLE_REGION`;
  5. the key prefix (`wceu-`/`wceu_ag_` → eu, `wc-`/`wc_ag_` → us).

  An unknown prefix raises; there is no default region.
- **Naming:** resources are plural nouns on the client (`client.events`, `client.policies`, `client.users.strikes`). Method names come from a fixed set: `check`, `check_many`, `check_stream`, `stream`, `create`, `update`, `delete`, `get`, `get_latest`, `get_by_external_id`, `get_graph`, `iter_graph`, `list`, `risk`, `usage`. Adding a name to the set is a deliberate decision, not a side effect of a new method. Parameters keep the API's field names (`environment_id`, `external_session_id`).
- **Required means required:** every Events and Runs route needs `environment_id`. Read it with `self._client._environment(environment_id)`, which raises `ValueError` when neither the call nor the client sets it. Pass `required=False` where the backend allows omission.
- **Update semantics:** on updates, `None` means "leave unchanged". Only policy `severity_level_id` can be cleared.
- **Sync and async parity:** every public method exists on both clients with the same name, signature and return type.
- **Retries:** POST checks are billable, so a POST is never resent once it may have reached the server.
  - Every method is retried after an error where the request was never sent (connect, connect-timeout or pool errors), on 429 and on 503.
  - A 429 waits at least 1 s. A 429 about the monthly quota is never retried.
  - GET is also retried on 502, 504 and transport errors.
  - A numeric `Retry-After` on a 429 is honored, clamped to `[MIN_RATE_LIMIT_RETRY_DELAY, MAX_RETRY_DELAY]`. Redirects
    are not followed.
- **Errors:** each status maps to its class in `_exceptions.py`. The message is `body["error"]` for JSON, otherwise the response text. `Authorization` is redacted from `.request` and `.response`.
- **Logging:** use the `logging.getLogger("whitecircle")` logger with a `NullHandler`. `WHITECIRCLE_LOG` only sets its level, and importing never calls `basicConfig`. Never log, or put in exception messages, reprs or test output: API keys, `Authorization` headers, webhook secrets or signatures, request or response bodies, query strings, event content or user identifiers.

## Commit and PR rules

- Every commit message MUST follow the [Conventional Commits 1.0.0 specification](https://www.conventionalcommits.org/en/v1.0.0/) using `<type>[optional scope][!]: <description>`. Use `feat` for features, `fix` for bug fixes, `refactor`, `docs`, `test`, `ci` or `chore` for the rest, and `!` or a `BREAKING CHANGE:` footer for breaking changes. Do not create a commit until its message conforms.
- Commits and PRs MUST NOT carry AI attribution: no `Co-Authored-By:` agent trailers, no "Generated with" footers, no session links. The human author owns the change. Do not create a commit or PR until it is free of them.
- Do not commit or push unless asked. Commit only your own paths (`git add <paths>`, never `git add -A`).
- Branch prefixes for pull requests: `feature/`, `fix/`, `refactor/`.
- To publish to `main`: `git pull --rebase origin main`, rerun the checks, then `git push origin main`. On a conflict in a shared file, keep both sides' lines. Never force-push.
- A user-visible change adds a line under *Unreleased* in `CHANGELOG.md`. Keep unrelated refactors out of the change.

## Release flow

1. Bump with `uv version --bump minor|patch`, which updates `pyproject.toml` and `uv.lock` (`_version.py` reads the installed metadata), and move *Unreleased* in `CHANGELOG.md` under the new version.
2. Commit `chore: release vX.Y.Z` on `main`, tag it `vX.Y.Z` and push the tag. `.github/workflows/release.yml` checks the tag against `uv version --short`, runs `uv build --no-sources` and creates a GitHub Release.
3. Publishing to PyPI uses Trusted Publishing only (no API tokens) and stays off until the repository variable `PUBLISH_TO_PYPI` is `true`. Never publish from a laptop.

Releases are manual and tag-driven, as `release.yml` implements; there is no release bot (step-by-step commands are in CONTRIBUTING.md).
Pre-1.0 versioning: a minor bump (`0.x.0`) may break the public API, a patch bump (`0.x.y`) never does, and `CHANGELOG.md` lists every break.
The API version pin stays `2026-06-01` until a new API version is deliberately adopted.

## CLAUDE.md

`CLAUDE.md` in the repo root contains exactly one line, which Claude Code expands as an import:

```text
@AGENTS.md
```

A stub file, unlike a symlink, survives Windows checkouts and zip downloads.
