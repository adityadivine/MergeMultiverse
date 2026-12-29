"""Local engine command line."""
import json
from dataclasses import asdict
from pathlib import Path

import typer

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Inspect the local engine."""


@app.command()
def status() -> None:
    """Show implemented capabilities."""
    typer.echo(
        "Local history preview available; universe construction and experiments are unavailable."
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


@app.command("github-repository")
def github_repository(owner: str, name: str) -> None:
    """Fetch limited public GitHub repository metadata."""
    from mergemultiverse.github import GitHubError, public_repository

    try:
        result = public_repository(owner, name)
    except GitHubError as exc:
        typer.echo(f"GitHub metadata unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-history")
def github_history(owner: str, name: str, sha: str, page: int = 1, limit: int = 30) -> None:
    """Fetch one bounded public GitHub history page pinned to a commit ID."""
    from mergemultiverse.github import GitHubError, public_history

    try:
        result = public_history(owner, name, sha, page, limit)
    except GitHubError as exc:
        typer.echo(f"GitHub history unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))


@app.command("github-default")
def github_default(owner: str, name: str) -> None:
    """Resolve a public GitHub repository's observed default branch to a commit."""
    from mergemultiverse.github import GitHubError, public_default_commit

    try:
        result = public_default_commit(owner, name)
    except GitHubError as exc:
        typer.echo(f"GitHub default branch unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(asdict(result)))
