"""Local engine command line."""
import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Inspect the local engine."""


@app.command()
def status() -> None:
    """Show implemented capabilities."""
    typer.echo(
        "Local history and temporary replay previews available; "
        "runtime experiments are unavailable."
    )


@app.command("history")
def show_history(
    repository: Path, revision: str = "HEAD", limit: int = 100, offset: int = 0,
    exclude: str | None = None,
) -> None:
    """Inspect bounded committed local history as JSON."""
    from mergemultiverse.history import HistoryError, inspect_history

    try:
        result = inspect_history(repository, revision, limit, offset, exclude)
    except HistoryError as exc:
        typer.echo(f"History unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, UnicodeError, ValueError) as exc:
        typer.echo(f"History unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("changes")
def show_changes(
    repository: Path, commit: str, limit: int = 1000, detect_renames: bool = False,
) -> None:
    """Summarize files changed by one non-merge commit as JSON."""
    from mergemultiverse.history import HistoryError, inspect_changes

    try:
        result = inspect_changes(repository, commit, limit, detect_renames)
    except HistoryError as exc:
        typer.echo(f"Changes unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, UnicodeError, ValueError) as exc:
        typer.echo(f"Changes unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("change-describe")
def change_describe(
    repository: Path, repository_id: str, commit: str,
    mainline: Annotated[int | None, typer.Option("--mainline")] = None,
    limit: int = 1000,
) -> None:
    """Describe a pinned commit diff and its provenance."""
    from mergemultiverse.change import describe_change
    from mergemultiverse.history import HistoryError

    try:
        result = describe_change(repository, repository_id, commit, mainline=mainline, limit=limit)
    except HistoryError as exc:
        typer.echo(f"Change unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, UnicodeError, ValueError) as exc:
        typer.echo(f"Change unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


def _github_token(authenticated: bool) -> str | None:
    if not authenticated:
        return None
    from mergemultiverse.github import GitHubError

    token = os.environ.get("MERGEMULTIVERSE_GITHUB_TOKEN")
    if not token:
        raise GitHubError("GitHub token environment variable is unavailable.")
    return token


@app.command("github-repository")
def github_repository(owner: str, name: str, authenticated: bool = False) -> None:
    """Fetch limited GitHub metadata, optionally using a local token."""
    from mergemultiverse.github import GitHubError, public_repository

    try:
        result = public_repository(owner, name, _github_token(authenticated))
    except GitHubError as exc:
        typer.echo(f"GitHub metadata unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-history")
def github_history(
    owner: str, name: str, sha: str, page: int = 1, limit: int = 30,
    authenticated: bool = False,
) -> None:
    """Fetch one bounded GitHub history page pinned to a commit ID."""
    from mergemultiverse.github import GitHubError, public_history

    try:
        result = public_history(owner, name, sha, page, limit, _github_token(authenticated))
    except GitHubError as exc:
        typer.echo(f"GitHub history unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-default")
def github_default(owner: str, name: str, authenticated: bool = False) -> None:
    """Resolve an observed GitHub default branch to a commit."""
    from mergemultiverse.github import GitHubError, public_default_commit

    try:
        result = public_default_commit(owner, name, _github_token(authenticated))
    except GitHubError as exc:
        typer.echo(f"GitHub default branch unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-pulls")
def github_pulls(owner: str, name: str, sha: str, authenticated: bool = False) -> None:
    """Look up GitHub pull request associations for a commit."""
    from mergemultiverse.github import GitHubError, commit_pull_requests

    try:
        result = commit_pull_requests(owner, name, sha, _github_token(authenticated))
    except GitHubError as exc:
        typer.echo(f"GitHub pull request associations unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-commit-tree")
def github_commit_tree(owner: str, name: str, sha: str, authenticated: bool = False) -> None:
    """Inspect pinned GitHub commit and tree identities."""
    from mergemultiverse.github import GitHubError, public_commit_tree

    try:
        result = public_commit_tree(owner, name, sha, _github_token(authenticated))
    except GitHubError as exc:
        typer.echo(f"GitHub commit metadata unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-tree")
def github_tree(owner: str, name: str, sha: str, authenticated: bool = False) -> None:
    """Inspect a bounded nonrecursive remote Git tree."""
    from mergemultiverse.github import GitHubError, public_tree

    try:
        result = public_tree(owner, name, sha, _github_token(authenticated))
    except GitHubError as exc:
        typer.echo(f"GitHub tree unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-snapshot")
def github_snapshot(
    owner: str, name: str, tree_sha: str, cache: Path | None = None,
) -> None:
    """Acquire a small verified remote tree closure and report metadata only."""
    from mergemultiverse.github import GitHubError, acquire_verified_snapshot
    from mergemultiverse.object_cache import CacheError, ObjectCache

    try:
        if cache is None:
            snapshot = acquire_verified_snapshot(owner, name, tree_sha)
        else:
            with ObjectCache(cache) as store:
                snapshot = acquire_verified_snapshot(owner, name, tree_sha, cache=store)
    except (GitHubError, CacheError) as exc:
        typer.echo(f"GitHub snapshot unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps({
        "root_tree": snapshot.root_tree,
        "tree_count": len(snapshot.trees),
        "blob_count": len(snapshot.blobs),
        "total_blob_bytes": snapshot.total_blob_bytes,
        "gitlinks_acquired": False,
        "commit_ancestry_acquired": False,
    }))


@app.command("github-ancestry")
def github_ancestry(owner: str, name: str, sha: str) -> None:
    """Inspect bounded remote ancestry metadata and unresolved parent IDs."""
    from mergemultiverse.github import GitHubError, acquire_remote_ancestry

    try:
        ancestry = acquire_remote_ancestry(owner, name, sha)
    except GitHubError as exc:
        typer.echo(f"GitHub ancestry unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps({**asdict(ancestry), "raw_commit_objects_verified": False}))


@app.command("github-commit")
def github_commit(owner: str, name: str, sha: str, cache: Path | None = None) -> None:
    """Verify a reconstructable commit; optionally use a trusted local cache."""
    from mergemultiverse.acquisition import VerifiedAcquisition
    from mergemultiverse.github import GitHubError, _validate_names
    from mergemultiverse.object_cache import CacheError, ObjectCache

    try:
        _validate_names(owner, name)
        if cache is None:
            result = VerifiedAcquisition(owner, name).commit(sha)
        else:
            with ObjectCache(cache) as store:
                result = VerifiedAcquisition(owner, name, store).commit(sha)
    except (GitHubError, CacheError) as exc:
        typer.echo(f"GitHub commit unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps({
        "oid": result.oid,
        "kind": result.kind,
        "object_bytes": len(result.data),
        "from_cache": result.from_cache,
        "object_identity_verified": True,
        "signature_verified": False,
        "repository_membership_verified": False,
    }))


@app.command("universe-build")
def universe_build(
    repository: Path, repository_id: str, base: str,
    change: Annotated[list[str] | None, typer.Option("--change")] = None,
    reference: str | None = None,
    mainline: Annotated[list[str] | None, typer.Option("--mainline")] = None,
    operation_mainline: Annotated[list[str] | None, typer.Option("--operation-mainline")] = None,
    pack: Annotated[Path | None, typer.Option("--pack")] = None,
) -> None:
    """Build a temporary universe by applying ordered commit diffs."""
    from mergemultiverse.history import HistoryError
    from mergemultiverse.universe import UniversePlan, construct_universe

    try:
        selections = []
        for selection in mainline or ():
            oid, _, number = selection.partition(":")
            if number not in {str(index) for index in range(1, 1001)}:
                raise HistoryError("Use --mainline COMMIT:PARENT_NUMBER.")
            selections.append((oid, int(number)))
        indexed = []
        for selection in operation_mainline or ():
            position, _, number = selection.partition(":")
            if (position not in {str(index) for index in range(1, 31)}
                    or number not in {str(index) for index in range(1, 1001)}):
                raise HistoryError("Use --operation-mainline OPERATION_INDEX:PARENT_NUMBER.")
            indexed.append((int(position), int(number)))
        plan = UniversePlan(repository_id, base, tuple(change or ()), reference, tuple(selections),
                            tuple(indexed))
        result = construct_universe(repository, plan, pack_path=pack)
    except HistoryError as exc:
        typer.echo(f"Universe unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, UnicodeError, ValueError) as exc:
        typer.echo(f"Universe unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(result.to_portable()))
    if result.status != "constructed":
        raise typer.Exit(1)


@app.command("universe-build-plan")
def universe_build_plan(
    repository: Path, plan_file: Path,
    pack: Annotated[Path | None, typer.Option("--pack")] = None,
) -> None:
    """Build a universe from a bounded v1 or v2 JSON plan."""
    from mergemultiverse.history import HistoryError
    from mergemultiverse.universe import construct_universe, load_universe_plan

    try:
        with plan_file.open("rb") as stream:
            plan = load_universe_plan(stream.read(65537))
        result = construct_universe(repository, plan, pack_path=pack)
    except HistoryError as exc:
        typer.echo(f"Universe unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, UnicodeError, ValueError) as exc:
        typer.echo(f"Universe unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(result.to_portable()))
    if result.status != "constructed":
        raise typer.Exit(1)


@app.command("search-plan")
def search_plan(
    plan_file: Path, strategy: str = "exhaustive", max_candidates: int = 100,
    max_seconds: float = 5, seed: int | None = None,
    constraint: Annotated[list[str] | None, typer.Option("--constraint")] = None,
) -> None:
    """Generate bounded candidate orderings without executing them."""
    from mergemultiverse.history import HistoryError
    from mergemultiverse.search import Constraint, generate_candidates
    from mergemultiverse.universe import UniversePlan

    try:
        with plan_file.open("rb") as stream:
            plan = UniversePlan.from_json(stream.read(65537))
        if constraint is not None and len(constraint) > 132:
            raise HistoryError("Too many ordering constraints.")
        constraints = []
        for item in constraint or ():
            parts = item.split(":")
            if (len(parts) != 3 or parts[0] not in {str(i) for i in range(1, 13)}
                    or parts[1] not in {str(i) for i in range(1, 13)}):
                raise HistoryError("Use --constraint BEFORE:AFTER:ORIGIN with one-based indexes.")
            constraints.append(Constraint(int(parts[0]), int(parts[1]), parts[2]))
        result = generate_candidates(plan, strategy=strategy, constraints=tuple(constraints),
                                     seed=seed, max_candidates=max_candidates,
                                     max_seconds=max_seconds)
    except HistoryError as exc:
        typer.echo(f"Search unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, UnicodeError, ValueError) as exc:
        typer.echo(f"Search unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    payload = asdict(result)
    payload["version"] = "1"
    payload["seed"] = str(result.seed) if result.seed is not None else None
    typer.echo(json.dumps(payload))


@app.command("commutativity")
def commutativity_cmd(
    repository: Path,
    base: str,
    change_a: str,
    change_b: str,
) -> None:
    """Analyze pairwise textual and tree-level commutativity for two commits."""
    from mergemultiverse.commutativity import analyze_pairwise_commutativity
    from mergemultiverse.history import HistoryError

    try:
        finding = analyze_pairwise_commutativity(repository, base, change_a, change_b)
    except HistoryError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(finding.to_portable(), sort_keys=True))


@app.command("dependencies")
def dependencies_cmd(
    repository: Path,
    base: str,
    changes: Annotated[list[str], typer.Argument()],
    max_pairs: int = 100,
) -> None:
    """Discover bounded structural and textual ordering dependencies."""
    from mergemultiverse.dependencies import discover_structural_dependencies
    from mergemultiverse.history import HistoryError

    try:
        report = discover_structural_dependencies(
            repository, base, changes, max_pairs=max_pairs
        )
    except HistoryError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(report.to_portable(), sort_keys=True))


@app.command("experiment-preflight")
def experiment_preflight_cmd(runtime: str = "docker") -> None:
    """Verify container runtime availability without running untrusted code."""
    from mergemultiverse.experiment import preflight_container_runtime
    from mergemultiverse.history import HistoryError

    try:
        info = preflight_container_runtime(runtime)
    except HistoryError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(info, sort_keys=True))


@app.command("adapters-detect")
def adapters_detect_cmd(workspace: Path) -> None:
    """Detect supported Python and JS/TS adapters in a directory without executing code."""
    from mergemultiverse.adapters import detect_adapters
    from mergemultiverse.history import HistoryError

    try:
        plans = detect_adapters(workspace)
    except HistoryError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps([p.to_portable() for p in plans], sort_keys=True))


@app.command("serve")
def serve_cmd(
    host: str = "127.0.0.1",
    port: int = 8765,
    allowed_origin: Annotated[list[str] | None, typer.Option("--allowed-origin")] = None,
) -> None:
    """Run the loopback-only local engine API server with an ephemeral session token."""
    from mergemultiverse.history import HistoryError
    from mergemultiverse.server import create_server

    try:
        srv = create_server(
            host=host,
            port=port,
            allowed_origins=frozenset(allowed_origin or ()),
        )
    except HistoryError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        json.dumps(
            {
                "host": host,
                "port": srv.server_address[1],
                "session_token": srv.session_token,
            },
            sort_keys=True,
        )
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
