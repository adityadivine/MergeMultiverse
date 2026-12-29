import json
import subprocess
import threading
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mergemultiverse.cli import app
from mergemultiverse.history import HistoryError, inspect_changes, inspect_history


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
    assert result.commits[0].is_merge is False
    ranged = inspect_history(tmp_path, head, exclude=first)
    assert ranged.excluded == first
    assert [commit.oid for commit in ranged.commits] == [head]
    with pytest.raises(HistoryError, match="pinned exclusion"):
        inspect_history(tmp_path, head, offset=1, exclude="HEAD")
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
    assert result.commits[0].is_merge is None
    with pytest.raises(HistoryError, match="shallow"):
        inspect_changes(clone, result.head)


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

    def fake_git(
        root: Path, *args: str, object_dir: Path | None = None,
        synthetic: bool = False, deadline: float | None = None, stdin_data: bytes | None = None,
        cancel: threading.Event | None = None,
    ) -> bytes:
        if args == ("--version",):
            return b"git version 2.35.1\n"
        return actual(root, *args, object_dir=object_dir, synthetic=synthetic, deadline=deadline,
                      stdin_data=stdin_data, cancel=cancel)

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


def test_change_summary_is_bounded_and_avoids_worktree(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "a.txt").write_text("one", encoding="utf-8")
    (tmp_path / "b.txt").write_text("two", encoding="utf-8")
    git(tmp_path, "add", "a.txt", "b.txt")
    git(tmp_path, "commit", "-m", "add files")
    commit = git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "a.txt").write_text("uncommitted", encoding="utf-8")
    summary = inspect_changes(tmp_path, commit, limit=1)
    assert summary.parent is None and summary.truncated
    assert len(summary.files) == 1 and summary.files[0].status == "A"
    assert summary.rename_detection == "not_performed"
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "uncommitted"
    result = CliRunner().invoke(app, ["changes", str(tmp_path), commit, "--limit", "1"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["truncated"] is True
    assert str(tmp_path) not in result.output


def test_change_summary_rejects_ambiguous_merges(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "base").write_text("base", encoding="utf-8")
    git(tmp_path, "add", "base")
    git(tmp_path, "commit", "-m", "base")
    branch = git(tmp_path, "branch", "--show-current")
    git(tmp_path, "checkout", "-b", "side")
    (tmp_path / "side").write_text("side", encoding="utf-8")
    git(tmp_path, "add", "side")
    git(tmp_path, "commit", "-m", "side")
    git(tmp_path, "checkout", branch)
    (tmp_path / "main").write_text("main", encoding="utf-8")
    git(tmp_path, "add", "main")
    git(tmp_path, "commit", "-m", "main")
    git(tmp_path, "merge", "--no-ff", "--no-edit", "side")
    with pytest.raises(HistoryError, match="explicit parent"):
        inspect_changes(tmp_path, git(tmp_path, "rev-parse", "HEAD"))


def test_change_summary_reports_rename_as_addition_and_deletion(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "old name").write_text("data", encoding="utf-8")
    git(tmp_path, "add", "old name")
    git(tmp_path, "commit", "-m", "add")
    parent = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "mv", "old name", "new name")
    git(tmp_path, "commit", "-m", "rename")
    summary = inspect_changes(tmp_path, git(tmp_path, "rev-parse", "HEAD"))
    assert summary.parent == parent
    assert {(item.status, item.path) for item in summary.files} == {
        ("D", "old name"), ("A", "new name"),
    }
    assert summary.rename_detection == "not_performed"
    assert not summary.truncated
    detected = inspect_changes(tmp_path, summary.commit, detect_renames=True)
    assert detected.rename_detection == "performed"
    assert len(detected.files) == 1
    assert (detected.files[0].status, detected.files[0].previous_path,
            detected.files[0].path, detected.files[0].similarity) == (
                "R", "old name", "new name", 100
            )
    cli = CliRunner().invoke(app, ["changes", str(tmp_path), summary.commit, "--detect-renames"])
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.output)["rename_detection"] == "performed"


def test_corrupt_git_object_is_rejected(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    file = tmp_path / "file.txt"
    file.write_text("first", encoding="utf-8")
    git(tmp_path, "add", "file.txt")
    git(tmp_path, "commit", "-m", "first")
    head = git(tmp_path, "rev-parse", "HEAD")
    blob = git(tmp_path, "rev-parse", "HEAD:file.txt")
    objects = tmp_path / ".git" / "objects"
    commit_file = objects / head[:2] / head[2:]
    blob_file = objects / blob[:2] / blob[2:]
    commit_file.chmod(0o644)
    commit_file.write_bytes(blob_file.read_bytes())
    with pytest.raises(HistoryError):
        inspect_history(tmp_path)


def test_rename_detection_reports_budget_skip(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    for number in range(101):
        (tmp_path / f"old-{number}").write_text("data", encoding="utf-8")
    git(tmp_path, "add", "--all")
    git(tmp_path, "commit", "-m", "add")
    for number in range(101):
        (tmp_path / f"old-{number}").rename(tmp_path / f"new-{number}")
    git(tmp_path, "add", "--all")
    git(tmp_path, "commit", "-m", "move")
    result = inspect_changes(tmp_path, git(tmp_path, "rev-parse", "HEAD"), detect_renames=True)
    assert result.rename_detection == "skipped_budget"
    assert len(result.files) == 202
    assert {item.status for item in result.files} == {"A", "D"}


def test_git_interrupt_reaps_child(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mergemultiverse import history

    original = subprocess.Popen
    children = []

    def interrupt_first_wait(*args, **kwargs):
        child = original(*args, **kwargs)
        children.append(child)
        wait = child.wait

        def interrupted(timeout=None):
            if timeout == 10:
                raise KeyboardInterrupt
            return wait(timeout)

        child.wait = interrupted
        return child

    monkeypatch.setattr(history.subprocess, "Popen", interrupt_first_wait)
    with pytest.raises(KeyboardInterrupt):
        history._git(tmp_path, "--version")
    assert children[0].returncode is not None
    assert children[0].stdout.closed



def test_git_subprocess_does_not_inherit_credentials_or_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import history

    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "file").write_text("fixture", encoding="utf-8")
    git(tmp_path, "add", "file")
    git(tmp_path, "commit", "-m", "fixture")
    real_popen = history.subprocess.Popen
    calls: list[tuple[object, dict]] = []

    def tracked_popen(args: object, **kwargs: object) -> object:
        calls.append((args, kwargs))
        return real_popen(args, **kwargs)

    monkeypatch.setenv("MERGEMULTIVERSE_GITHUB_TOKEN", "test_secret_value")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(history.subprocess, "Popen", tracked_popen)
    inspect_history(tmp_path)
    assert calls
    for args, kwargs in calls:
        assert args[0] in {"/usr/bin/git", "/bin/git", "/usr/local/bin/git"}
        assert kwargs["env"]["PATH"] == "/usr/bin:/bin:/usr/local/bin"
        assert "MERGEMULTIVERSE_GITHUB_TOKEN" not in kwargs["env"]


def test_temporary_directory_cannot_overlap_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import history

    git(tmp_path, "init")
    monkeypatch.setattr(history, "gettempdir", lambda: str(tmp_path))
    with pytest.raises(HistoryError, match="outside the source"):
        inspect_history(tmp_path)


def test_expired_git_deadline_does_not_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import history

    def unexpected_spawn(*args: object, **kwargs: object) -> None:
        pytest.fail("Expired deadline must not spawn Git.")

    monkeypatch.setattr(history.subprocess, "Popen", unexpected_spawn)
    with pytest.raises(HistoryError, match="deadline exceeded"):
        history._git(tmp_path, "--version", deadline=history.time.monotonic() - 1)


def test_git_wait_uses_remaining_deadline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mergemultiverse import history

    original = history.subprocess.Popen
    timeouts: list[float] = []

    def tracked_spawn(*args, **kwargs):
        child = original(*args, **kwargs)
        wait = child.wait

        def tracked_wait(timeout=None):
            if timeout is not None:
                timeouts.append(timeout)
            return wait(timeout=timeout)

        child.wait = tracked_wait
        return child

    monkeypatch.setattr(history.subprocess, "Popen", tracked_spawn)
    history._git(tmp_path, "--version", deadline=history.time.monotonic() + 5)
    assert timeouts and 0 < timeouts[0] <= 5
    assert timeouts[-1] == 2


def test_git_output_limit_is_distinct_from_command_failure(tmp_path: Path) -> None:
    from mergemultiverse import history

    git(tmp_path, "init")
    (tmp_path / "large").write_bytes(b"x" * (1024 * 1024 + 8192))
    oid = git(tmp_path, "hash-object", "-w", "large")
    with pytest.raises(history.GitOutputLimit):
        history._git(tmp_path, "cat-file", "blob", oid)
    with pytest.raises(history.GitTimeout):
        history._git(tmp_path, "--version", deadline=history.time.monotonic() - 1)


def test_cancelled_git_child_is_reaped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mergemultiverse import history

    original = history.subprocess.Popen
    cancelled = threading.Event()
    children = []

    def start_then_cancel(*args, **kwargs):
        child = original(*args, **kwargs)
        children.append(child)
        cancelled.set()
        return child

    monkeypatch.setattr(history.subprocess, "Popen", start_then_cancel)
    with pytest.raises(history.GitCancelled):
        history._git(tmp_path, "--version", cancel=cancelled)
    assert children[0].returncode is not None
    assert children[0].stdout.closed


def test_expired_snapshot_deadline(tmp_path: Path) -> None:
    from mergemultiverse import history

    git(tmp_path, "init")
    with pytest.raises(HistoryError, match="snapshot inspection limit"):
        with history._isolated_metadata(tmp_path, deadline=history.time.monotonic() - 1):
            pytest.fail("Expired snapshot must not yield a repository.")

