import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mergemultiverse.cli import app
from mergemultiverse.history import HistoryError, inspect_history


def git(root: Path, *args: str) -> str:
    output = subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)
    return output.decode().strip()


def test_real_history_is_bounded_and_preserves_worktree(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    source = tmp_path / "example.txt"
    source.write_text("one", encoding="utf-8")
    git(tmp_path, "add", "example.txt")
    git(tmp_path, "commit", "-m", "first")
    first = git(tmp_path, "rev-parse", "HEAD")
    source.write_text("two", encoding="utf-8")
    git(tmp_path, "commit", "-am", "second")
    head = git(tmp_path, "rev-parse", "HEAD")
    source.write_text("local changes", encoding="utf-8")
    before = git(tmp_path, "status", "--porcelain")
    result = inspect_history(tmp_path, limit=1)
    assert result.head == head
    assert result.truncated and not result.shallow
    assert result.commits[0].parents == (first,)
    assert result.commits[0].committed_at_unix > 0
    assert result.next_offset == 1
    page = inspect_history(tmp_path, head, limit=1, offset=1)
    assert page.commits[0].oid == first
    assert page.next_offset is None
    with pytest.raises(HistoryError, match="pinned"):
        inspect_history(tmp_path, "HEAD", limit=1, offset=1)
    assert source.read_text(encoding="utf-8") == "local changes"
    assert git(tmp_path, "status", "--porcelain") == before
    cli = CliRunner().invoke(app, ["history", str(tmp_path), "--limit", "1"])
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.output)["truncated"] is True
    assert str(tmp_path) not in cli.output
    with pytest.raises(HistoryError):
        inspect_history(tmp_path, "--all")
    with pytest.raises(HistoryError):
        inspect_history(tmp_path, limit=0)
    nested = tmp_path / "nested"
    nested.mkdir()
    with pytest.raises(HistoryError):
        inspect_history(nested)


def test_missing_repository_fails_without_path_leak(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["history", str(tmp_path / "missing")])
    assert result.exit_code == 1
    assert str(tmp_path) not in result.output


def test_shallow_history_reports_missing_ancestry(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init")
    git(source, "config", "user.name", "Fixture")
    git(source, "config", "user.email", "fixture@example.invalid")
    file = source / "file.txt"
    file.write_text("one", encoding="utf-8")
    git(source, "add", "file.txt")
    git(source, "commit", "-m", "one")
    file.write_text("two", encoding="utf-8")
    git(source, "commit", "-am", "two")
    clone = tmp_path / "shallow"
    subprocess.check_call(
        ["git", "clone", "--no-local", "--depth=1", str(source), str(clone)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    result = inspect_history(clone)
    assert result.shallow
    assert not result.truncated
    assert len(result.commits) == 1


def test_repository_hook_is_not_run(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    file = tmp_path / "file.txt"
    file.write_text("data", encoding="utf-8")
    git(tmp_path, "add", "file.txt")
    git(tmp_path, "commit", "-m", "one")
    hook = tmp_path / ".git" / "hooks" / "post-checkout"
    hook.write_text("#!/bin/sh\ntouch triggered\n", encoding="utf-8")
    hook.chmod(0o755)
    inspect_history(tmp_path)
    assert not (tmp_path / "triggered").exists()


def test_old_git_is_rejected_before_inspection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import history

    calls: list[tuple[str, ...]] = []

    def old_git(root: Path, *args: str) -> bytes:
        calls.append(args)
        return b"git version 2.35.1\n"

    monkeypatch.setattr(history, "_git", old_git)
    with pytest.raises(HistoryError, match="2.36"):
        inspect_history(tmp_path)
    assert calls == [("--version",)]
