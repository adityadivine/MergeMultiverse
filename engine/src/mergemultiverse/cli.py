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
) -> None:
    """Inspect bounded committed local history as JSON."""
    from mergemultiverse.history import HistoryError, inspect_history

    try:
        result = inspect_history(repository, revision, limit, offset)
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


@app.command("universe-build")
def universe_build(
    repository: Path, repository_id: str, base: str,
    change: Annotated[list[str] | None, typer.Option("--change")] = None,
    reference: str | None = None,
    mainline: Annotated[list[str] | None, typer.Option("--mainline")] = None,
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
        plan = UniversePlan(repository_id, base, tuple(change or ()), reference, tuple(selections))
        result = construct_universe(repository, plan)
    except HistoryError as exc:
        typer.echo(f"Universe unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, UnicodeError, ValueError) as exc:
        typer.echo(f"Universe unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))
    if result.status != "constructed":
        raise typer.Exit(1)
