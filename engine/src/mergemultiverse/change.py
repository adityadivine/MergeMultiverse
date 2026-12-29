"""Describe the precise commit diff used by the universe preview."""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from mergemultiverse.history import HistoryError, _git, _isolated_metadata
from mergemultiverse.universe import UniversePlan


@dataclass(frozen=True)
class ChangeDescription:
    change_id: str
    repository_id: str
    commit: str
    parents: tuple[str, ...]
    base: str | None
    target: str
    mainline: int | None
    kind: str
    patch_sha256: str
    affected_paths: tuple[str, ...]
    paths_truncated: bool
    provenance: str
    git_version: str
    limitations: tuple[str, ...]
    version: str = field(default="1", init=False)


def describe_change(
    repository: Path, repository_id: str, commit: str, *, mainline: int | None = None,
    limit: int = 1000,
) -> ChangeDescription:
    """Inspect one pinned commit and its selected parent without modifying the source."""
    UniversePlan(repository_id, commit, ())
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise HistoryError("Path limit must be between 1 and 1000.")
    if mainline is not None and (type(mainline) is not int or not 1 <= mainline <= 1000):
        raise HistoryError("Select a valid mainline parent.")
    root = repository.resolve()
    if not root.is_dir():
        raise HistoryError("Repository directory is unavailable.")
    deadline = time.monotonic() + 120
    with _isolated_metadata(root, deadline=deadline) as (shadow, objects):
        def run(*args: str) -> bytes:
            return _git(shadow, *args, object_dir=objects, deadline=deadline)

        version = run("--version").decode("ascii", errors="replace")
        match = re.match(r"git version (\d+)\.(\d+)", version)
        if match is None or tuple(map(int, match.groups())) < (2, 36):
            raise HistoryError("Git 2.36 or newer is required.")
        if run("rev-parse", "--is-shallow-repository") == b"true\n":
            raise HistoryError("Change descriptions are unavailable for shallow repositories.")
        run("fsck", "--strict", "--full", "--no-reflogs", "--no-dangling", "--no-progress")
        row = run("rev-list", "--parents", "--max-count=1", commit).decode("ascii").split()
        if (not row or row[0] != commit
                or any(not re.fullmatch(r"[a-f0-9]{40}", value) for value in row)):
            raise HistoryError("Invalid or unavailable Git commit.")
        parents = tuple(row[1:])
        if len(parents) == 0 and mainline is None:
            base = None
            diff_base = ("--root", commit)
        elif len(parents) == 1 and mainline is None:
            base = parents[0]
            diff_base = (base, commit)
        elif len(parents) > 1 and mainline is not None and mainline <= len(parents):
            base = parents[mainline - 1]
            diff_base = (base, commit)
        else:
            raise HistoryError("A merge requires an explicit valid mainline; other commits do not.")
        common = ("--no-renames", "--no-ext-diff", "--no-textconv", "-r", "--no-commit-id")
        patch = run("diff-tree", "--binary", "--full-index", *common, "-p", *diff_base)
        raw_paths = run("diff-tree", *common, "--name-only", "-z", *diff_base)
        if raw_paths and not raw_paths.endswith(b"\0"):
            raise HistoryError("Invalid Git path output.")
        paths = []
        for raw in raw_paths.split(b"\0")[:-1]:
            try:
                path = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise HistoryError("Non-UTF-8 paths are unsupported.") from exc
            if (not path or len(path) > 4096 or path.startswith("/")
                    or any(part in {"", ".", ".."} for part in path.split("/"))):
                raise HistoryError("Invalid Git change path.")
            paths.append(path)
        patch_digest = hashlib.sha256(patch).hexdigest()
        identity = {"version": "1", "repository_id": repository_id, "commit": commit,
                    "parents": parents, "base": base, "mainline": mainline,
                    "kind": "apply_commit_diff", "patch_sha256": patch_digest}
        encoded = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("ascii")
        return ChangeDescription(
            hashlib.sha256(encoded).hexdigest(), repository_id, commit, parents, base, commit,
            mainline, "apply_commit_diff", patch_digest, tuple(paths[:limit]), len(paths) > limit,
            "isolated_local_git_snapshot", version.strip(),
            ("Caller-supplied repository identity is not independently verified.",
             "Patch is a Git diff, not a cherry-pick or reconstructed merge.",
             "Renames are not detected; affected paths and contents may be private."),
        )
