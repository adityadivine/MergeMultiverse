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
