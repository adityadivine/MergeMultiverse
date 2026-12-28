"""Bounded local Git history inspection; no worktree commands or project code."""
from __future__ import annotations

import os
import re
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path


class HistoryError(Exception):
    """Repository inspection failed without exposing local configuration."""


@dataclass(frozen=True)
class Commit:
    oid: str
    parents: tuple[str, ...]
    committed_at_unix: int


@dataclass(frozen=True)
class History:
    head: str
    commits: tuple[Commit, ...]
    truncated: bool
    shallow: bool
    offset: int
    next_offset: int | None


def _git(root: Path, *args: str) -> bytes:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"})
    command = ["git", "--no-pager", "-c", "protocol.allow=never",
               "-c", "core.fsmonitor=false", "-c", "core.hooksPath=",
               "-C", str(root), *args]
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   env=env, stdin=subprocess.DEVNULL)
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
        code = process.wait(timeout=10)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        reader.join()
        raise HistoryError("Git inspection timed out.") from exc
    reader.join()
    if process.stdout is not None:
        process.stdout.close()
    if exceeded or code != 0:
        raise HistoryError("Git inspection failed or exceeded its output limit.")
    return b"".join(chunks)


def inspect_history(
    repository: Path, revision: str = "HEAD", limit: int = 100, offset: int = 0,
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
    if not re.fullmatch(revision_pattern, revision):
        raise HistoryError("Revision must be HEAD, a full SHA-1 ID or a branch/tag ref.")
    root = repository.resolve()
    if not root.is_dir():
        raise HistoryError("Repository directory is unavailable.")
    version_output = _git(root, "--version").decode("ascii", errors="replace")
    match = re.match(r"git version (\d+)\.(\d+)", version_output)
    if match is None or tuple(map(int, match.groups())) < (2, 36):
        raise HistoryError("Git 2.36 or newer is required for safe fsmonitor handling.")
    if _git(root, "rev-parse", "--is-bare-repository") != b"false\n":
        raise HistoryError("A non-bare repository root is required.")
    if _git(root, "rev-parse", "--show-prefix") != b"\n":
        raise HistoryError("Select the repository root.")
    raw_head = _git(root, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}")
    head = raw_head.decode("ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{40}", head):
        raise HistoryError("Only SHA-1 repositories are currently supported.")
    raw = _git(root, "rev-list", "--timestamp", "--parents", f"--max-count={limit + 1}",
               f"--skip={offset}", head)
    commits: list[Commit] = []
    for line in raw.decode("ascii").splitlines():
        fields = line.split()
        if (len(fields) < 2 or not re.fullmatch(r"[0-9]{1,20}", fields[0])
                or any(not re.fullmatch(r"[a-f0-9]{40}", oid) for oid in fields[1:])):
            raise HistoryError("Invalid Git commit metadata.")
        commits.append(Commit(fields[1], tuple(fields[2:]), int(fields[0])))
    shallow = _git(root, "rev-parse", "--is-shallow-repository") == b"true\n"
    truncated = len(commits) > limit
    next_offset = offset + limit if truncated and offset + limit <= 100_000 else None
    return History(head, tuple(commits[:limit]), truncated, shallow, offset, next_offset)
