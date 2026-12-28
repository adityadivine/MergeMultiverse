# MergeMultiverse

What if software had evolved differently?

MergeMultiverse is planned as a local-first laboratory for constructing and comparing alternative Git histories using reproducible evidence. It is currently in research and architecture; no product functionality is available yet. See [PLAN.md](PLAN.md), [RESEARCH.md](RESEARCH.md) and [PROGRESS.md](PROGRESS.md). Results from future experiments will be bounded observations, not proof of what people would have done in an alternate history.

## Development foundation

Requires Node.js 22 with Corepack, Python 3.12 or 3.13, and uv. From the repository root run `corepack pnpm install --frozen-lockfile --ignore-scripts`, then `corepack pnpm check`. Run the local preview with `corepack pnpm --filter @mergemultiverse/web dev`. From `engine/`, run `uv sync --locked` and `uv run --locked mergemultiverse status`. Engine checks are `uv run --locked ruff check .`, `uv run --locked mypy src` and `uv run --locked pytest`. Installs require access to package registries.

Local history preview: `uv run --locked mergemultiverse history /path/to/repository --limit 100` prints a pinned HEAD, commit IDs, parent IDs and commit timestamps, plus truncation and shallow-history flags. Continue a page using `--revision` set to the previously returned `head` and `--offset` set to `next_offset`; offsets are capped at 100,000. It reads committed history and does not check out or run project code. Git 2.36 or newer is required. Only non-bare SHA-1 repository roots and HEAD, full SHA-1 IDs or explicit branch/tag refs are supported. The preview does not acquire remotes, include commit metadata, construct universes or execute experiments; Git security hardening and broader adversarial verification are ongoing.
