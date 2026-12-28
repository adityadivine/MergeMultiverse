from typer.testing import CliRunner

from mergemultiverse.cli import app


def test_status_is_explicit_about_missing_engine() -> None:
    result = CliRunner().invoke(app, ["status"])
    assert result.exit_code == 0
    assert "experiments are unavailable" in result.output
