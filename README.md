# MergeMultiverse

What if software had evolved differently?

MergeMultiverse is planned as a local-first laboratory for constructing and comparing alternative Git histories using reproducible evidence. It currently provides a limited local history preview; the experimental laboratory remains in development. See [PLAN.md](PLAN.md), [RESEARCH.md](RESEARCH.md) and [PROGRESS.md](PROGRESS.md). Results from future experiments will be bounded observations, not proof of what people would have done in an alternate history.

## Development foundation

Requires Node.js 22 with Corepack, Python 3.12 or 3.13, and uv. From the repository root run `corepack pnpm install --frozen-lockfile --ignore-scripts`, then `corepack pnpm check`. Run the local preview with `corepack pnpm --filter @mergemultiverse/web dev`. From `engine/`, run `uv sync --locked` and `uv run --locked mergemultiverse status`. Run engine checks in a verified isolated environment: `uv run --locked ruff check .`, `uv run --locked mypy src` and `uv run --locked pytest`. Installs require access to package registries.

Local history preview: `uv run --locked mergemultiverse history /path/to/repository --limit 100` prints a pinned HEAD, commit IDs, parent IDs and commit timestamps, plus truncation and shallow-history flags. Continue a page using `--revision` set to the previously returned `head` and `--offset` set to `next_offset`; offsets are capped at 100,000. It reads committed history and does not check out or run project code. Git 2.36 or newer is required. Only non-bare SHA-1 repository roots and HEAD, full SHA-1 IDs or explicit branch/tag refs are supported. The reader requires POSIX descriptor-relative no-follow APIs and currently fails closed on Windows. Snapshots are limited to 256 MiB, 200,000 metadata entries and 30 seconds; each request also runs a bounded strict Git object-integrity check; hard-linked objects, alternate object stores, symlinks and filesystem crossings are rejected. Do not use this preview with untrusted or concurrently modified repositories: its filesystem isolation remains under review. For a full commit ID, `uv run --locked mergemultiverse changes /path/to/repository COMMIT --limit 100` returns a bounded file-status summary. Rename detection is off by default; `--detect-renames` requests Git similarity detection when there are at most 100 additions and 100 deletions. Results explicitly say whether detection was performed, skipped for budget or not requested; an unrecognized rename can still appear as an addition and a deletion. Merge commits and shallow repositories are rejected because parent semantics may be ambiguous. The history preview does not include author metadata or execute experiments; Git security hardening and broader adversarial verification are ongoing.


Public GitHub metadata preview: `uv run --locked mergemultiverse github-repository OWNER NAME` requests limited public metadata from the fixed GitHub API host. It does not clone a repository or use proxies or redirects. It reports rate limits and request failures; A live anonymous snapshot acquisition has passed previously; individual metadata paths may have different verification coverage.

Public GitHub history preview: `uv run --locked mergemultiverse github-history OWNER NAME FULL_SHA --limit 30` requests a bounded page anchored to the supplied lowercase SHA-1 ID. Pass the returned `next_page` through `--page`; the application reconstructs requests on the fixed API host instead of following header URLs. `end_of_history` applies to the returned page and does not prove that earlier pages were collected. A full page without a next link is treated conservatively as potentially incomplete, and page 1000 is a hard cap. This path does not clone or execute remote code. See PROGRESS.md for path-specific verification coverage. `uv run --locked mergemultiverse github-default OWNER NAME` resolves the observed default branch to a commit for use as the history anchor. Branch names are restricted to a conservative ASCII subset; the branch can move between metadata lookup and resolution, and failures do not fall back to a different revision.

GitHub lookups are anonymous by default. To opt in to authenticated access, set the local `MERGEMULTIVERSE_GITHUB_TOKEN` environment variable and add `--authenticated`; do not place the token in command arguments or repository files. The token is passed to the fixed API host without redirects or proxies and is not included in result fields. Private repository names and metadata returned by an authorized lookup can still be sensitive. Live authenticated and anonymous API behavior remains unverified.

For local history, `--exclude REVISION` lists commits reachable from the selected head but absent from the excluded revision’s ancestry. Continue with both IDs returned by the first page. Shallow repositories reject range requests. The `is_merge` field is null when a shallow history hides parent information.

Use `github-pulls OWNER NAME FULL_SHA` for the first page of pull request associations reported by GitHub for a pinned commit. The result records the endpoint, retrieval time and whether more associations may exist. An empty page does not establish that a commit was never part of a pull request.


### Verified remote objects

Use `uv run --locked mergemultiverse github-snapshot OWNER NAME TREE_SHA`
to acquire a bounded verified tree closure. Add `--cache objects.sqlite3`
to reuse verified trees and blobs from a trusted local directory. Use
`github-commit OWNER NAME COMMIT_SHA --cache objects.sqlite3` to verify
supported reconstructed commit representations. Both commands report
metadata rather than raw object contents.

The snapshot is limited to 32 distinct tree/blob objects, 8 MiB of blob
payload and a 60-second elapsed-time budget checked between operations.
Gitlinks and commit ancestry are not acquired by the snapshot command.
General remote cloning is not implemented. Unsupported commit representations
fail closed. Object identity does not establish signature validity or
repository membership. Cache hits do not establish fresh remote provenance.

See [acquisition architecture](docs/architecture/M02_OBJECT_ACQUISITION.md)
and [security boundaries](docs/security/M02_ACQUISITION_BOUNDARIES.md)
for limitations and verification details.



Universe preview (M03): `uv run --locked mergemultiverse universe-build /path/to/repository REPOSITORY_UUID BASE_SHA --change COMMIT_SHA --reference REFERENCE_SHA`. Repeat `--change` for ordered commits; omit `--reference` when no reference is available. The caller supplies the canonical UUID and exact SHA-1 IDs. This applies commit diffs with `git apply --cached --3way` to a private index; it is not Git cherry-pick or merge reconstruction. For a merge change, pass `--mainline COMMIT:PARENT_NUMBER` with a one-based parent number. For repeated occurrences, use `--operation-mainline OPERATION_INDEX:PARENT_NUMBER` for each selected occurrence; indexes are one-based and the two selection forms cannot be mixed. Root changes are supported; shallow repositories remain unsupported. The result distinguishes plan, tree and synthetic commit IDs, reports conflicts and compares a selected reference tree when provided. `EXACT_TREE_MATCH` is tree equality only, not proof of identical history or runtime behavior. Objects are discarded unless `--pack` names a new file outside the source repository. The optional pack contains the constructed history, including base ancestry that may be private; review it before sharing. Experiment execution is not implemented. The preview has only been tested on Linux in synthetic fixtures; do not use it with untrusted or concurrently modified repositories.

An existing v1 or v2 JSON plan can be constructed with `uv run --locked mergemultiverse universe-build-plan /path/to/repository plan.json`. The plan is limited to 64 KiB and rejects unknown or duplicate fields. V2 can mix pinned commit diffs and explicitly supplied patches of up to 32 KiB each. See `packages/contracts/examples/universe-plan-v2.json`; base64 patches contain the original source data and may be sensitive. A patch can include caller-asserted GitHub PR metadata, but the engine does not verify that metadata or reproduce the merge. The supplied repository UUID is not independently bound to the selected repository.

Construction commands emit versioned `universe-result-v1` JSON containing the plan ID, not the input plan itself; retain the plan separately for reproducibility. A portable result does not prove that referenced Git objects remain available.

Inspect a change with `uv run --locked mergemultiverse change-describe /path/to/repository REPOSITORY_UUID COMMIT_SHA`. For a merge, add `--mainline PARENT_NUMBER`. The result includes the selected base and parents, diff digest, bounded affected paths and explicit limitations; those paths may disclose private names.

Search preview: `uv run --locked mergemultiverse search-plan plan.json --strategy sampled --seed 42 --max-candidates 10`. This generates candidate orderings without constructing or executing them. Use `--strategy exhaustive` or `--strategy pairwise`, and optional one-based constraints such as `--constraint 1:2:user`. The result identifies the base plan, coverage and stop reason; retain the plan to recover each operation's full semantics. Heuristic constraints are not accepted as search restrictions.
