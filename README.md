# MergeMultiverse

What if software had evolved differently?

MergeMultiverse is planned as a local-first laboratory for constructing and comparing alternative Git histories using reproducible evidence. It is currently in research and architecture; no product functionality is available yet. See [PLAN.md](PLAN.md), [RESEARCH.md](RESEARCH.md) and [PROGRESS.md](PROGRESS.md). Results from future experiments will be bounded observations, not proof of what people would have done in an alternate history.

## Development foundation

Requires Node.js 22 with Corepack, Python 3.12 or 3.13, and uv. From the repository root run `corepack pnpm install --frozen-lockfile --ignore-scripts`, then `corepack pnpm check`. Run the local preview with `corepack pnpm --filter @mergemultiverse/web dev`. From `engine/`, run `uv sync --locked` and `uv run --locked mergemultiverse status`. Engine checks are `uv run --locked ruff check .`, `uv run --locked mypy src` and `uv run --locked pytest`. Installs require access to package registries.

Only the foundation and a shared capabilities schema are present. It cannot yet inspect repositories, construct universes or execute experiments.
