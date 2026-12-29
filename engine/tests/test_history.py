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
    assert "Repository directory is unavailable" in result.output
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



def test_source_configuration_is_not_read(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "file.txt").write_text("data", encoding="utf-8")
    git(tmp_path, "add", "file.txt")
    git(tmp_path, "commit", "-m", "one")
    expected = git(tmp_path, "rev-parse", "HEAD")
    # A malformed included config makes ordinary Git commands fail if it is read.
    (tmp_path / ".git" / "hostile-config").write_text("[invalid\n", encoding="utf-8")
    with (tmp_path / ".git" / "config").open("a", encoding="utf-8") as stream:
        stream.write("\n[include]\n    path = hostile-config\n")
    assert inspect_history(tmp_path).head == expected


def test_alternate_object_store_is_rejected(tmp_path: Path) -> None:
    git(tmp_path, "init")
    info = tmp_path / ".git" / "objects" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "alternates").write_text("/outside/objects\n", encoding="utf-8")
    with pytest.raises(HistoryError, match="Alternate"):
        inspect_history(tmp_path)


def test_packed_refs_are_resolved_without_source_config(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "file.txt").write_text("data", encoding="utf-8")
    git(tmp_path, "add", "file.txt")
    git(tmp_path, "commit", "-m", "one")
    head = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "tag", "snapshot")
    git(tmp_path, "pack-refs", "--all")
    assert inspect_history(tmp_path, "refs/tags/snapshot").head == head


def test_old_git_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mergemultiverse import history

    git(tmp_path, "init")
    actual = history._git

    def fake_git(root: Path, *args: str, object_dir: Path | None = None) -> bytes:
        if args == ("--version",):
            return b"git version 2.35.1\n"
        return actual(root, *args, object_dir=object_dir)

    monkeypatch.setattr(history, "_git", fake_git)
    with pytest.raises(HistoryError, match="2.36"):
        inspect_history(tmp_path)


def test_symlinked_ref_and_object_metadata_are_rejected(tmp_path: Path) -> None:
    git(tmp_path, "init")
    info = tmp_path / ".git" / "objects" / "info"
    (info / "alternates").symlink_to(tmp_path / "missing")
    with pytest.raises(HistoryError, match="Alternate|Symbolic"):
        inspect_history(tmp_path)
    (info / "alternates").unlink()
    refs = tmp_path / ".git" / "refs"
    outside = tmp_path / "outside"
    outside.mkdir()
    (refs / "bad").symlink_to(outside, target_is_directory=True)
    with pytest.raises(HistoryError, match="Symbolic"):
        inspect_history(tmp_path)


def test_symlinked_object_directory_entry_is_rejected(tmp_path: Path) -> None:
    git(tmp_path, "init")
    outside = tmp_path / "outside"
    outside.mkdir()
    objects = tmp_path / ".git" / "objects"
    (objects / "aa").symlink_to(outside, target_is_directory=True)
    with pytest.raises(HistoryError, match="Symbolic Git metadata"):
        inspect_history(tmp_path)


def test_hardlinked_git_metadata_is_rejected(tmp_path: Path) -> None:
    git(tmp_path, "init")
    outside = tmp_path / "outside"
    outside.write_text("not a Git object", encoding="utf-8")
    objects = tmp_path / ".git" / "objects" / "ab"
    objects.mkdir()
    (objects / "linked").hardlink_to(outside)
    with pytest.raises(HistoryError, match="hard link"):
        inspect_history(tmp_path)


def test_object_swap_to_symlink_cannot_escape_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import history

    git(tmp_path, "init")
    objects = tmp_path / ".git" / "objects" / "ab"
    objects.mkdir()
    victim = objects / "victim"
    victim.write_text("ordinary file", encoding="utf-8")
    secret = tmp_path / "outside"
    secret.write_text("private", encoding="utf-8")
    actual_open = history.os.open
    swapped = False

    def swap_open(
        path: str | bytes | int, flags: int, mode: int = 0o777, *, dir_fd: int | None = None,
    ) -> int:
        nonlocal swapped
        if path == "victim" and not swapped:
            swapped = True
            victim.unlink()
            victim.symlink_to(secret)
        return actual_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(history.os, "open", swap_open)
    # The capability guard must recognize the wrapper as supporting directory FDs.
    monkeypatch.setattr(history.os, "supports_dir_fd", history.os.supports_dir_fd | {swap_open})
    with pytest.raises(HistoryError, match="safely snapshot"):
        inspect_history(tmp_path)
    assert swapped
    assert secret.read_text(encoding="utf-8") == "private"


def test_platform_without_descriptor_support_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import history

    monkeypatch.setattr(history.os, "supports_fd", set())
    with pytest.raises(HistoryError, match="unsupported on this platform"):
        inspect_history(tmp_path)


def test_object_modified_during_copy_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import history

    git(tmp_path, "init")
    objects = tmp_path / ".git" / "objects" / "ab"
    objects.mkdir()
    victim = objects / "victim"
    victim.write_bytes(b"original")
    identity = victim.stat()
    actual_read = history.os.read
    changed = False

    def changing_read(fd: int, length: int) -> bytes:
        nonlocal changed
        info = history.os.fstat(fd)
        if not changed and (info.st_dev, info.st_ino) == (identity.st_dev, identity.st_ino):
            changed = True
            victim.write_bytes(b"modified content")
        return actual_read(fd, length)

    monkeypatch.setattr(history.os, "read", changing_read)
    with pytest.raises(HistoryError, match="changed during snapshot"):
        inspect_history(tmp_path)
    assert changed
