"""Bounded local Git history inspection; no worktree commands or project code."""
from __future__ import annotations

import os
import re
import stat
import subprocess
import threading
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile, gettempdir
from typing import IO


class HistoryError(Exception):
    """Repository inspection failed without exposing local configuration."""


class GitTimeout(HistoryError):
    """A Git operation exceeded its time budget."""


class GitOutputLimit(HistoryError):
    """A Git operation exceeded its bounded output allowance."""


class GitCancelled(HistoryError):
    """A caller cancelled a Git operation or metadata snapshot."""


@dataclass(frozen=True)
class Commit:
    oid: str
    parents: tuple[str, ...]
    committed_at_unix: int
    is_merge: bool | None


@dataclass(frozen=True)
class History:
    head: str
    commits: tuple[Commit, ...]
    truncated: bool
    shallow: bool
    offset: int
    next_offset: int | None
    excluded: str | None = None


def _git(
    root: Path, *args: str, object_dir: Path | None = None, synthetic: bool = False,
    deadline: float | None = None, stdin_data: bytes | None = None,
    cancel: threading.Event | None = None,
) -> bytes:
    if cancel is not None and cancel.is_set():
        raise GitCancelled("Git operation cancelled.")
    timeout = 10.0 if deadline is None else min(10.0, deadline - time.monotonic())
    if timeout <= 0:
        raise GitTimeout("Git operation deadline exceeded.")
    # Never inherit repository-controlled PATH entries, credentials, or Git variables.
    executable = next((path for path in ("/usr/bin/git", "/bin/git", "/usr/local/bin/git")
                       if Path(path).is_file()), None)
    if executable is None:
        raise HistoryError("Git is unavailable in the supported system locations.")
    env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "LC_ALL": "C",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1",
           "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"}
    if object_dir is not None:
        env["GIT_OBJECT_DIRECTORY"] = str(object_dir)
    if synthetic:
        env.update({"GIT_AUTHOR_NAME": "MergeMultiverse",
                    "GIT_AUTHOR_EMAIL": "universe@local.invalid",
                    "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z",
                    "GIT_COMMITTER_NAME": "MergeMultiverse",
                    "GIT_COMMITTER_EMAIL": "universe@local.invalid",
                    "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z"})
    command = [executable, "--no-pager", "-c", "protocol.allow=never",
               "-c", "core.fsmonitor=false", "-c", "core.hooksPath=",
               "-C", str(root), *args]
    if stdin_data is not None and len(stdin_data) > 1024:
        raise HistoryError("Git input limit exceeded.")
    try:
        with ExitStack() as stack:
            git_stdin: int | IO[bytes] = subprocess.DEVNULL
            if stdin_data is not None:
                input_file = stack.enter_context(TemporaryFile())
                input_file.write(stdin_data)
                input_file.seek(0)
                git_stdin = input_file
            process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env=env, stdin=git_stdin,
            )
    except OSError as exc:
        raise HistoryError("Git is unavailable.") from exc
    chunks: list[bytes] = []
    exceeded = False

    def collect() -> None:
        nonlocal exceeded
        assert process.stdout is not None
        size = 0
        while chunk := process.stdout.read(8192):
            size += len(chunk)
            if size > 1024 * 1024:
                exceeded = True
                process.kill()
                break
            chunks.append(chunk)

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    try:
        if cancel is None:
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise GitTimeout("Git inspection timed out.") from exc
        else:
            end = time.monotonic() + timeout
            while True:
                if cancel.is_set():
                    raise GitCancelled("Git operation cancelled.")
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise GitTimeout("Git inspection timed out.")
                try:
                    code = process.wait(timeout=min(0.1, remaining))
                    break
                except subprocess.TimeoutExpired:
                    continue
    finally:
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired as exc:
            raise HistoryError("Git subprocess cleanup timed out.") from exc
        reader.join(timeout=2)
        if reader.is_alive():
            raise HistoryError("Git output cleanup timed out.")
        if process.stdout is not None:
            process.stdout.close()
    if exceeded:
        raise GitOutputLimit("Git inspection exceeded its output limit.")
    if code != 0:
        raise HistoryError("Git inspection failed or exceeded its output limit.")
    return b"".join(chunks)


@contextmanager
def _isolated_metadata(
    root: Path, *, deadline: float | None = None, cancel: threading.Event | None = None,
) -> Iterator[tuple[Path, Path]]:
    """Copy bounded Git objects and refs with descriptor-relative no-follow opens.

    This intentionally fails closed on platforms without the required POSIX APIs.
    The source is read only; Git sees only the resulting temporary repository.
    """
    if not (all(hasattr(os, name) for name in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"))
            and os.open in os.supports_dir_fd and os.scandir in os.supports_fd):
        raise HistoryError("Secure Git metadata snapshots are unsupported on this platform.")
    if len(root.parts) > 64:
        raise HistoryError("Repository path nesting limit exceeded.")
    temporary_root = Path(gettempdir()).resolve()
    if temporary_root.is_relative_to(root):
        raise HistoryError("Temporary directory must be outside the source repository.")
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    snapshot_deadline = time.monotonic() + 30
    if deadline is not None:
        snapshot_deadline = min(snapshot_deadline, deadline)
    count = 0
    total = 0
    object_limit = 256 * 1024 * 1024
    metadata_limit = 8 * 1024 * 1024
    metadata_bytes = 0

    def changed(before: os.stat_result, after: os.stat_result) -> bool:
        old = (before.st_dev, before.st_ino, before.st_mode, before.st_nlink, before.st_size,
               before.st_mtime_ns, before.st_ctime_ns)
        new = (after.st_dev, after.st_ino, after.st_mode, after.st_nlink, after.st_size,
               after.st_mtime_ns, after.st_ctime_ns)
        return old != new

    def budget() -> None:
        if cancel is not None and cancel.is_set():
            raise GitCancelled("Git snapshot cancelled.")
        if count > 200000 or time.monotonic() >= snapshot_deadline:
            raise HistoryError("Git snapshot inspection limit exceeded.")

    def copy_file(parent: int, name: str, target: Path, *, metadata: bool) -> None:
        nonlocal count, total, metadata_bytes
        count += 1
        budget()
        descriptor = os.open(name, file_flags, dir_fd=parent)
        try:
            before = os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise HistoryError("Unsupported Git metadata file or hard link.")
            if before.st_dev != source_device:
                raise HistoryError("Git metadata crosses a filesystem boundary.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                while chunk := os.read(descriptor, 1024 * 1024):
                    total += len(chunk)
                    if metadata:
                        metadata_bytes += len(chunk)
                    if total > object_limit or metadata_bytes > metadata_limit:
                        raise HistoryError("Git snapshot size limit exceeded.")
                    budget()
                    output.write(chunk)
                    budget()
            if changed(before, os.fstat(descriptor)):
                raise HistoryError("Git metadata changed during snapshot.")
        finally:
            os.close(descriptor)

    def copy_tree(source: int, target: Path, *, metadata: bool, depth: int = 0) -> None:
        nonlocal count
        if depth > 64:
            raise HistoryError("Git metadata nesting limit exceeded.")
        before = os.fstat(source)
        if before.st_dev != source_device:
            raise HistoryError("Git metadata crosses a filesystem boundary.")
        target.mkdir(parents=True, exist_ok=True)
        with os.scandir(source) as entries:
            for entry in entries:
                budget()
                if entry.is_symlink():
                    raise HistoryError("Symbolic Git metadata is not supported.")
                if not metadata and depth == 1 and entry.name in ("alternates", "http-alternates"):
                    raise HistoryError("Alternate Git object stores are not supported.")
                if entry.is_dir(follow_symlinks=False):
                    count += 1
                    budget()
                    descriptor = os.open(entry.name, directory_flags, dir_fd=source)
                    try:
                        copy_tree(descriptor, target / entry.name, metadata=metadata,
                                  depth=depth + 1)
                    finally:
                        os.close(descriptor)
                else:
                    copy_file(source, entry.name, target / entry.name, metadata=metadata)
        if changed(before, os.fstat(source)):
            raise HistoryError("Git metadata changed during snapshot.")

    try:
        with ExitStack() as stack, TemporaryDirectory(prefix="mergemultiverse-") as temporary:
            descriptor = os.open("/", directory_flags)
            stack.callback(os.close, descriptor)
            for part in root.parts[1:]:
                descriptor = os.open(part, directory_flags, dir_fd=descriptor)
                stack.callback(os.close, descriptor)
            source = os.open(".git", directory_flags, dir_fd=descriptor)
            stack.callback(os.close, source)
            source_device = os.fstat(source).st_dev
            shadow = Path(temporary)
            budget()
            _git(shadow, "init", "--bare", "--template=", ".", deadline=snapshot_deadline,
                 cancel=cancel)
            # git init creates these paths; replace only in this private temporary directory.
            (shadow / "HEAD").unlink()
            copy_file(source, "HEAD", shadow / "HEAD", metadata=True)
            for name in ("packed-refs", "shallow"):
                try:
                    copy_file(source, name, shadow / name, metadata=True)
                except FileNotFoundError:
                    pass
            try:
                refs = os.open("refs", directory_flags, dir_fd=source)
            except FileNotFoundError:
                refs = None
            if refs is not None:
                stack.callback(os.close, refs)
                copy_tree(refs, shadow / "refs", metadata=True)
            objects = os.open("objects", directory_flags, dir_fd=source)
            stack.callback(os.close, objects)
            copy_tree(objects, shadow / "objects", metadata=False)
            budget()
            yield shadow, shadow / "objects"
    except OSError as exc:
        raise HistoryError("Cannot safely snapshot Git metadata.") from exc


def inspect_history(
    repository: Path, revision: str = "HEAD", limit: int = 100, offset: int = 0,
    exclude: str | None = None,
) -> History:
    """Resolve and traverse a bounded committed history of a repository root."""
    if not 1 <= limit <= 1000:
        raise HistoryError("History limit must be between 1 and 1000.")
    if not 0 <= offset <= 100_000:
        raise HistoryError("History offset must be between 0 and 100000.")
    if offset and not re.fullmatch(r"[a-fA-F0-9]{40}", revision):
        raise HistoryError("Continue history using the previously pinned commit ID.")
    revision_pattern = (r"(?:HEAD|[a-fA-F0-9]{40}|"
                        r"refs/(?:heads|tags)/[A-Za-z0-9][A-Za-z0-9._/-]{0,240})")
    if not re.fullmatch(revision_pattern, revision) or (
        exclude is not None and not re.fullmatch(revision_pattern, exclude)
    ):
        raise HistoryError("Revisions must be HEAD, full SHA-1 IDs or branch/tag refs.")
    if offset and exclude is not None and not re.fullmatch(r"[a-fA-F0-9]{40}", exclude):
        raise HistoryError("Continue history using the previously pinned exclusion ID.")
    root = repository.resolve()
    if not root.is_dir():
        raise HistoryError("Repository directory is unavailable.")
    with _isolated_metadata(root) as (shadow, objects):
        version_output = _git(shadow, "--version").decode("ascii", errors="replace")
        match = re.match(r"git version (\d+)\.(\d+)", version_output)
        if match is None or tuple(map(int, match.groups())) < (2, 36):
            raise HistoryError("Git 2.36 or newer is required for safe fsmonitor handling.")
        _git(shadow, "fsck", "--strict", "--full", "--no-reflogs", "--no-dangling",
             "--no-progress", object_dir=objects)
        def resolve(ref: str) -> str:
            value = _git(shadow, "rev-parse", "--verify", "--end-of-options",
                         f"{ref}^{{commit}}", object_dir=objects).decode("ascii").strip()
            if not re.fullmatch(r"[a-f0-9]{40}", value):
                raise HistoryError("Only SHA-1 repositories are currently supported.")
            return value

        head = resolve(revision)
        shallow = _git(shadow, "rev-parse", "--is-shallow-repository") == b"true\n"
        if shallow and exclude is not None:
            raise HistoryError("Commit ranges require complete ancestry.")
        excluded = resolve(exclude) if exclude is not None else None
        selection = (head,) if excluded is None else (head, f"^{excluded}")
        raw = _git(shadow, "rev-list", "--timestamp", "--parents", f"--max-count={limit + 1}",
                   f"--skip={offset}", *selection, object_dir=objects)
        commits: list[Commit] = []
        for line in raw.decode("ascii").splitlines():
            fields = line.split()
            if (len(fields) < 2 or not re.fullmatch(r"[0-9]{1,20}", fields[0])
                    or any(not re.fullmatch(r"[a-f0-9]{40}", oid) for oid in fields[1:])):
                raise HistoryError("Invalid Git commit metadata.")
            parents = tuple(fields[2:])
            is_merge = None if shallow and not parents else len(parents) > 1
            commits.append(Commit(fields[1], parents, int(fields[0]), is_merge))
        truncated = len(commits) > limit
        next_offset = offset + limit if truncated and offset + limit <= 100_000 else None
        return History(
            head, tuple(commits[:limit]), truncated, shallow, offset, next_offset, excluded
        )


@dataclass(frozen=True)
class FileChange:
    status: str
    path: str
    previous_path: str | None = None
    similarity: int | None = None


@dataclass(frozen=True)
class ChangeSummary:
    commit: str
    parent: str | None
    files: tuple[FileChange, ...]
    truncated: bool
    rename_detection: str = "not_performed"


def inspect_changes(
    repository: Path, commit: str, limit: int = 1000, detect_renames: bool = False,
) -> ChangeSummary:
    """Summarize a single-parent commit without running diff helpers or text conversion."""
    if not re.fullmatch(r"[a-fA-F0-9]{40}", commit):
        raise HistoryError("Select a full SHA-1 commit ID.")
    if not 1 <= limit <= 1000:
        raise HistoryError("File limit must be between 1 and 1000.")
    root = repository.resolve()
    if not root.is_dir():
        raise HistoryError("Repository directory is unavailable.")
    with _isolated_metadata(root) as (shadow, objects):
        version = _git(shadow, "--version").decode("ascii", errors="replace")
        match = re.match(r"git version (\d+)\.(\d+)", version)
        if match is None or tuple(map(int, match.groups())) < (2, 36):
            raise HistoryError("Git 2.36 or newer is required for safe fsmonitor handling.")
        _git(shadow, "fsck", "--strict", "--full", "--no-reflogs", "--no-dangling",
             "--no-progress", object_dir=objects)
        if _git(shadow, "rev-parse", "--is-shallow-repository") == b"true\n":
            raise HistoryError("Change summaries are unavailable for shallow repositories.")
        row = _git(shadow, "rev-list", "--parents", "--max-count=1", commit,
                   object_dir=objects).decode("ascii").split()
        if not row or any(not re.fullmatch(r"[a-f0-9]{40}", oid) for oid in row):
            raise HistoryError("Invalid or unavailable Git commit.")
        if len(row) > 2:
            raise HistoryError("Merge commits require explicit parent semantics; unsupported here.")
        def changes_with(options: tuple[str, ...]) -> list[FileChange]:
            raw = _git(shadow, "diff-tree", "--root", "--no-commit-id", *options,
                       "--no-ext-diff", "--no-textconv", "--name-status", "-z", "-r",
                       row[0], object_dir=objects)
            parts = raw.split(b"\0")
            if not parts or parts[-1] != b"":
                raise HistoryError("Invalid Git change summary.")

            def decode_path(value: bytes) -> str:
                try:
                    path = value.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise HistoryError("Non-UTF-8 paths are not supported.") from exc
                unsafe = path.startswith("/") or any(
                    part in {"", ".", ".."} for part in path.split("/")
                )
                if not path or len(path) > 4096 or unsafe:
                    raise HistoryError("Invalid Git change path.")
                return path

            files: list[FileChange] = []
            index = 0
            while index < len(parts) - 1:
                try:
                    status = parts[index].decode("ascii")
                    index += 1
                    if re.fullmatch(r"R[0-9]{1,3}", status):
                        similarity = int(status[1:])
                        if similarity > 100 or index + 1 >= len(parts) - 1:
                            raise HistoryError("Invalid Git rename summary.")
                        previous = decode_path(parts[index])
                        path = decode_path(parts[index + 1])
                        index += 2
                        files.append(FileChange("R", path, previous, similarity))
                    elif status in {"A", "D", "M", "T"} and index < len(parts) - 1:
                        files.append(FileChange(status, decode_path(parts[index])))
                        index += 1
                    else:
                        raise HistoryError("Invalid Git change summary.")
                except UnicodeDecodeError as exc:
                    raise HistoryError("Invalid Git change status.") from exc
            return files

        files = changes_with(("--no-renames",))
        rename_detection = "not_performed"
        if detect_renames:
            additions = sum(item.status == "A" for item in files)
            deletions = sum(item.status == "D" for item in files)
            if additions > 100 or deletions > 100:
                rename_detection = "skipped_budget"
            else:
                files = changes_with(("--find-renames=50%", "-l100"))
                rename_detection = "performed"
        return ChangeSummary(row[0], row[1] if len(row) == 2 else None,
                             tuple(files[:limit]), len(files) > limit, rename_detection)
