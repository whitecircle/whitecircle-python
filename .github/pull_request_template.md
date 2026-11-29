## What changed and why

<!-- One or two sentences. Link the issue if there is one. -->

## Checklist

- [ ] `uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest` passes
- [ ] `uv build --no-sources` passes, if packaging or metadata changed
- [ ] Tests assert what the SDK sends and cover the sync and async clients
- [ ] README and `docs/` updated if the public API changed
- [ ] `CHANGELOG.md` updated under "Unreleased" for a user-visible change
- [ ] Commits follow Conventional Commits and carry no AI attribution
