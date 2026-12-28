"""Local engine command line."""
import typer

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Inspect the local engine."""


@app.command()
def status() -> None:
    """Show implemented capabilities."""
    typer.echo("Foundation only: repository analysis and experiments are unavailable.")
