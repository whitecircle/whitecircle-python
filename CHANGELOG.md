# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- `AsyncWhiteCircle.events.check_stream()` awaits the token source's `close()` when it is `async` and the source has
  no `aclose()`. A flagged or abandoned reply left such a source open, with a "never awaited" warning.

## [0.2.0] - 2026-12-02

### Breaking changes

- Removed `applies_to`, `content_type`, `AppliesTo` and `ContentType` from `policies` and `metrics` (`create()`,
  `update()`, `list()`), the `Policy` model and type exports. Target Policies with `event_selector_list` and
  `role_list` instead:
  - `applies_to="output"` -> `role_list=["assistant"]`; `applies_to="input"` -> `role_list=["user"]`;
    `applies_to="any"` -> `role_list=[]`. Note that `tool/arguments` defaults to the user side: `role_list=[]` or
    `["user"]` judges tool-call arguments as is, or pass `role="assistant"` on `Event.tool_call(...)` so an
    assistant-only Policy judges the agent's own tool calls.
  - `content_type="artifact"` -> `event_selector_list=[EventSelector(type="artifact")]`; `content_type="session"` ->
    `event_selector_list=[EventSelector(type="message", field="content"), EventSelector(type="message", field="delta")]`;
    `content_type="any"` -> both (the server default when `event_selector_list` is omitted).
  - `list(applies_to=...)` / `list(content_type=...)` -> filter `list()` on `role_list` / `event_selector_list`.
- Removed `"reset"` from `SelectorType` (the API rejects `"reset"` selectors).
- `EventSelector` now validates `type` and `field` at construction: non-`artifact` selectors require `field` to be one
  of that type's allowed fields, and `artifact` selectors reject `field` (use `kind` instead), raising
  `ValidationError` (a `ValueError`).
- `policies.create()` and `metrics.create()` now require a non-empty `rules` sequence (omitting `rules` raises
  `TypeError`; passing `[]` raises `ValueError`).
- `Event.reference()` now rejects `"reset"` (statically via `SelectorType` and at runtime with `ValueError`).
- `Field.is_in()` and `Field.not_in()` now reject bare `str`, `bytes` and `bytearray` values (statically and with
  `TypeError`) instead of iterating characters.

### Added

- `Event.tool_call()`, `tool_result()`, `tool_definition()`, and `agent()` now accept optional `role=` to override
  Policy direction (for example `Event.tool_call(..., role="assistant")` so an assistant-only Policy judges an agent's
  own tool calls).
- `artifacts.check()` now accepts optional `trace_id` and `span_id`.
- `EventsRateLimit` (`limit`, `remaining`, `reset`, `window`) on `EventCheckResult.rate_limit`,
  `EventsCheckResult.rate_limit`, and `APIStatusError.rate_limit`, parsed from `x-ratelimit-events-*` response headers
  (`None` when absent).
- HTTP `429` retries now honor a numeric `Retry-After` header (clamped between `MIN_RATE_LIMIT_RETRY_DELAY` and
  `MAX_RETRY_DELAY`), falling back to exponential backoff when absent or non-numeric.

### Fixed

- `Webhooks.parse()` no longer attaches the raw `pydantic.ValidationError` as `__cause__`, keeping webhook payload
  content out of formatted tracebacks.
- Streaming: `close()` now clears the socket so post-close calls raise `WhiteCircleError`; binary WebSocket frames
  raise `StreamError("invalid_frame", ...)` instead of leaking `httpx2` exceptions; `connect()` honors the client read
  timeout while waiting for `ready`.

## [0.1.0] - 2026-11-29

0.1.0 is the first published release. It targets API version `2026-06-01` only and provides sync and async
clients on `httpx2` for the following:

- Events: one at a time, in batches, and streamed over WebSocket;
- run graphs and Artifacts;
- Policies, Metrics and Conditions;
- users: risk, strikes, appeals and properties;
- usage;
- webhook verification.

The client core was rewritten after an unreleased preview, and its behaviour now follows the backend rather than
the public docs where the two disagree.

### Breaking changes since the unreleased preview

- **Python and HTTP stack**
  - Python 3.11+ is required (the preview supported 3.9).
  - The client runs on `httpx2`, so `http_client=` takes an `httpx2.Client` or `httpx2.AsyncClient`.
- **Configuration**
  - `environment_id` is required on every Events and run-graph call, and a missing one raises `ValueError`.
  - US keys (`wc-`) now go to the US host; `wcus-` is not a prefix.
  - A key with an unknown prefix and no `region` or `base_url` raises instead of defaulting to EU.
  - `api_version` and `WHITECIRCLE_API_VERSION` are removed: every request sends `whitecircle-version: 2026-06-01`.
  - `whitecircle.enable_logging()` is removed; set `WHITECIRCLE_LOG` or configure the `whitecircle` logger.
- **Retries**
  - POST requests are resent only when they were never sent, or on 429 and 503.
  - 408 is not retried, `Retry-After` is not read, a monthly-quota 429 is not retried, and redirects are not
    followed.
- **Removed APIs**
  - The legacy Sessions API (`client.sessions`).
  - The `whitecircle[halo]` extra.
- **Event constructors**
  - `Event.agent_input/agent_instructions/agent_output/agent_state` are replaced by `Event.agent(value, field=...)`.
  - `Event.reasoning()` and `Event.function_*()` are removed; build those Events with `Event(type=...)`.
  - `Event.image()` and `client.artifacts.check()` take an `ArtifactContent` (`ArtifactContent.from_url()` or
    `.from_bytes()`) instead of `url=`, `data=` or `path=`.
  - `ArtifactContent.kind` is `Literal["image"]`: the API supports only images.
  - `client.artifacts.check(metadata=...)` is typed `ArtifactMetadata`: groups of scalars such as
    `{"user": {"id": ...}}`, the only shape the API accepts.
- **Results**
  - `result.internal_event_id` is now `result.event.internal_event_id`.
  - `result.flagged_policy_names` is removed; use `result.flagged_policies`.
  - `created_at`, `updated_at`, `started_at` and `finished_at` on Event lookups, Artifact results and run-graph
    nodes are timezone-aware datetimes instead of strings, like the timestamps on Policies, Conditions and
    strikes.
  - Batch results are no longer indexable or iterable: use `batch.results`, or the typed buckets such as
    `batch.messages`.
- **Streaming**
  - `check_stream()` no longer retries, and its `max_retries` argument and the `result.retries` and
    `result.internal_event_ids` fields are removed.
  - `stream.poll()` is replaced by `stream.receive(timeout=0)`, and `stream.internal_event_id` by
    `stream.result.internal_event_id`.
- **Run graph**
  - `runs.get_full_graph()`, `iter_graph_pages()` and the graph navigation helpers are replaced by
    `runs.iter_graph()`.
- **Policies and Conditions**
  - In `policies.update()` and `conditions.update()`, `None` means "keep". Only `severity_level_id=None` clears a
    field.
  - `field()` remains, but `all_of()` and `match_all()` are removed.
  - `Expression.to_dict()` no longer adds `"op": "and"` to groups: the API stores only `and` groups and drops it.
- **Users and usage**
  - `UserRisk.restricted` is removed.
  - `action` is the action's title as configured for the team (for example `"Suspend"`).
  - Strike timestamps are datetimes.
  - `strikes.create()` needs exactly one user identifier and exactly one session ID.
  - `UsageReport.total_usd` is removed; costs are integer `*_micros`.
- **Webhooks**
  - `Webhooks.unwrap()` parses the real nested envelope into `WebhookEvent`, with `session`, `artifact` and
    `strike_action_update` parts.
  - `SessionWebhookEvent` and `StrikeActionWebhookEvent` are removed.

[Unreleased]: https://github.com/whitecircle/whitecircle-python/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/whitecircle/whitecircle-python/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/whitecircle/whitecircle-python/releases/tag/v0.1.0
