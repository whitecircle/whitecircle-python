# Contributing

The rules for code, tests, commits and releases are in [AGENTS.md](AGENTS.md). This page covers how to get set up.

## Set up

You need [uv](https://docs.astral.sh/uv/) 0.13 or newer. uv installs a Python 3.11+ interpreter if you have none.

```sh
git clone https://github.com/whitecircle/whitecircle-python.git
cd whitecircle-python
uv sync
```

## Checks

Run the same checks as CI before you open a pull request:

```sh
uv run ruff format .
uv run ruff check .
uv run pyright
uv run pytest
```

`uv run pytest` never touches the network. HTTP goes through `httpx2.MockTransport` using the `MockAPI` fixtures in
`tests/conftest.py`. Each test asserts the request the SDK sends and covers both the sync and the async client.

To check packaging, run `uv build --no-sources`.

## Live tests

`tests/live/` runs the SDK against the real API. The tests are marked `live` and left out of `uv run pytest`. They need
a sandbox key and Environment, and skip without a key:

```sh
export WHITECIRCLE_API_KEY=... WHITECIRCLE_ENVIRONMENT_ID=...  # optional: WHITECIRCLE_REGION, WHITECIRCLE_BASE_URL
uv run pytest -m live
```

- A run makes about a dozen billable Event and image checks.
- Everything it creates is named `sdk-live-<random>`. It deactivates its Policies, Metrics and Conditions afterwards
  and never changes anything else.
- Results are stored a few seconds after a check, so lookups retry their 404s for up to 30 s.
- The streaming tests skip when streaming is off for the Environment.
- Strikes, appeals and user properties cannot be removed, so that test runs only with
  `WHITECIRCLE_LIVE_USER_WRITES=1`.

## Pull requests

- Branch from `main` with a `feature/`, `fix/` or `refactor/` prefix.
- Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) (`feat:`, `fix:`, `docs:`, ...).
- Add tests for behaviour changes, and add a line under *Unreleased* in `CHANGELOG.md` for user-visible ones.
- Ask before adding a runtime dependency.
- Never commit API keys or webhook secrets.

The SDK follows the backend and https://whitecircle.com/docs/latest/openapi.json. If the docs and the API disagree,
open an issue rather than coding around it.

## Releasing

Maintainers release by hand from `main`; pushing a `vX.Y.Z` tag runs `.github/workflows/release.yml`. Before 1.0 a
minor bump may break the public API and a patch bump never does (see "Release flow" in [AGENTS.md](AGENTS.md)).

```sh
git switch main && git pull --rebase origin main
uv version --bump minor   # or --bump patch; updates pyproject.toml and uv.lock
# In CHANGELOG.md, move the [Unreleased] entries under "## [X.Y.Z] - YYYY-MM-DD" and update the links at the bottom.
uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest && uv build --no-sources
git add pyproject.toml uv.lock CHANGELOG.md
git commit -m "chore: release vX.Y.Z"
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin main vX.Y.Z
```

The workflow checks that the tag matches `uv version --short`, reruns the checks, builds the package and creates a
GitHub Release. It publishes to PyPI only after two one-time steps:

1. On pypi.org, add a trusted publisher for `whitecircle`: owner `whitecircle`, repository `whitecircle-python`,
   workflow `release.yml`, environment `pypi`.
2. In the GitHub repository, set the variable `PUBLISH_TO_PYPI` to `true`.

To report a vulnerability, see [SECURITY.md](SECURITY.md).
