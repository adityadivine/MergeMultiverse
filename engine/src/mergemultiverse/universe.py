"""Construct bounded alternative trees in an isolated temporary Git index."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Event
from uuid import UUID

from mergemultiverse.history import (
    GitCancelled,
    GitOutputLimit,
    GitTimeout,
    HistoryError,
    _git,
    _isolated_metadata,
)


@dataclass(frozen=True)
class ApplyCommitDiff:
    """One explicit commit-diff operation; this is not a cherry-pick or merge."""

    commit: str
    mainline: int | None = None
    kind: str = field(default="apply_commit_diff", init=False)


@dataclass(frozen=True)
class RevertCommitDiff(ApplyCommitDiff):
    """Apply the inverse of a pinned commit diff to the current tree."""

    kind: str = field(default="revert_commit_diff", init=False)


@dataclass(frozen=True)
class ApplyCommitSeries:
    """An ordered series of commit diffs, preserving each selected parent."""

    commits: tuple[ApplyCommitDiff, ...]
    kind: str = field(default="apply_commit_series", init=False)


@dataclass(frozen=True)
class MergeCommit:
    """Merge a pinned commit into the current synthetic history."""

    commit: str
    kind: str = field(default="merge_commit", init=False)


@dataclass(frozen=True)
class UniversePlan:
    repository_id: str
    base: str
    changes: tuple[str, ...]
    reference: str | None = None
    mainlines: tuple[tuple[str, int], ...] = ()
    operation_mainlines: tuple[tuple[int, int], ...] = ()
    version: str = field(default="1", init=False)
    policy: str = field(default="git-apply-cached-3way-v1", init=False)

    @classmethod
    def from_json(cls, payload: bytes) -> UniversePlan:
        """Parse a bounded v1 plan without accepting duplicate or unknown fields."""
        if len(payload) > 65536:
            raise HistoryError("Universe plan exceeds the size limit.")

        def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise HistoryError("Duplicate universe plan field.")
                result[key] = value
            return result

        try:
            data = json.loads(payload, object_pairs_hook=unique)
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise HistoryError("Invalid universe plan JSON.") from exc
        if not isinstance(data, dict) or set(data) != {
            "version", "repository_id", "base", "reference", "operations", "policy"
        }:
            raise HistoryError("Invalid universe plan fields.")
        if data["version"] != "1" or data["policy"] != "git-apply-cached-3way-v1":
            raise HistoryError("Unsupported universe plan version or policy.")
        repo, base, reference, operations = (
            data["repository_id"], data["base"], data["reference"], data["operations"]
        )
        if (not isinstance(repo, str) or not isinstance(base, str)
                or (reference is not None and not isinstance(reference, str))
                or not isinstance(operations, list) or len(operations) > 30):
            raise HistoryError("Invalid universe plan values.")
        changes: list[str] = []
        mainlines: list[tuple[int, int]] = []
        for index, operation in enumerate(operations, start=1):
            if (not isinstance(operation, dict) or set(operation) not in (
                    {"kind", "commit"}, {"kind", "commit", "mainline"})
                    or operation["kind"] != "apply_commit_diff"
                    or not isinstance(operation["commit"], str)):
                raise HistoryError("Invalid universe plan operation.")
            changes.append(operation["commit"])
            if "mainline" in operation:
                parent = operation["mainline"]
                if type(parent) is not int or not 1 <= parent <= 1000:
                    raise HistoryError("Invalid universe plan mainline.")
                mainlines.append((index, parent))
        return cls(repo, base, tuple(changes), reference, operation_mainlines=tuple(mainlines))

    def __post_init__(self) -> None:
        try:
            identity = str(UUID(self.repository_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise HistoryError("Repository identity must be a UUID.") from exc
        if identity != self.repository_id:
            raise HistoryError("Repository identity must be a canonical UUID.")
        if len(self.changes) > 30:
            raise HistoryError("A universe supports at most 30 changes.")
        identifiers = (self.base, *self.changes)
        if self.reference is not None:
            identifiers += (self.reference,)
        if any(not isinstance(oid, str) or not re.fullmatch(r"[a-f0-9]{40}", oid)
               for oid in identifiers):
            raise HistoryError("Base and changes must be full lowercase SHA-1 IDs.")

        if self.mainlines and self.operation_mainlines:
            raise HistoryError("Do not mix commit and operation mainline selections.")
        selected: set[str] = set()
        for commit, parent in self.mainlines:
            if (commit not in self.changes or commit in selected
                    or type(parent) is not int or not 1 <= parent <= 1000):
                raise HistoryError("Select one valid mainline per merge change.")
            if self.changes.count(commit) != 1:
                raise HistoryError("Repeated merge changes require operation-specific mainlines.")
            selected.add(commit)
        indices: set[int] = set()
        for index, parent in self.operation_mainlines:
            if (type(index) is not int or not 1 <= index <= len(self.changes)
                    or index in indices or type(parent) is not int or not 1 <= parent <= 1000):
                raise HistoryError("Select one valid mainline per operation index.")
            indices.add(index)

    @property
    def operations(self) -> tuple[ApplyCommitDiff, ...]:
        mainlines = dict(self.mainlines)
        indexed = dict(self.operation_mainlines)
        return tuple(ApplyCommitDiff(oid, indexed.get(index, mainlines.get(oid)))
                     for index, oid in enumerate(self.changes, start=1))

    def canonical_bytes(self) -> bytes:
        data = {"version": self.version, "repository_id": self.repository_id, "base": self.base,
                "reference": self.reference,
                "operations": [{"kind": op.kind, "commit": op.commit,
                                **({"mainline": op.mainline} if op.mainline is not None else {})}
                               for op in self.operations],
                "policy": self.policy}
        return json.dumps(data, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True).encode("ascii")

    @property
    def identity(self) -> str:
        return hashlib.sha256(self.canonical_bytes()).hexdigest()


@dataclass(frozen=True)
class PullRequestSource:
    """Caller-supplied GitHub provenance; no remote identity has been verified."""

    owner: str
    repository: str
    number: int
    base: str
    head: str
    provider: str = field(default="github", init=False)
    verification: str = field(default="user_asserted", init=False)

    def __post_init__(self) -> None:
        if (not isinstance(self.owner, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", self.owner)
                or not isinstance(self.repository, str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", self.repository)
                or self.repository in {".", ".."}
                or type(self.number) is not int or not 1 <= self.number <= 2**31 - 1
                or not isinstance(self.base, str) or not re.fullmatch(r"[a-f0-9]{40}", self.base)
                or not isinstance(self.head, str) or not re.fullmatch(r"[a-f0-9]{40}", self.head)):
            raise HistoryError("Invalid pull request provenance.")


@dataclass(frozen=True)
class ApplyPatch:
    """An explicitly supplied patch; it is not a cherry-pick or merge."""

    content: bytes
    pull_request: PullRequestSource | None = None
    squashed: bool = False

    @property
    def kind(self) -> str:
        if self.squashed:
            return "apply_squashed_pull_request"
        return "apply_pull_request_patch" if self.pull_request is not None else "apply_patch"


@dataclass(frozen=True)
class UniversePlanV2:
    """A bounded ordered mix of pinned commit diffs and supplied patch bytes."""

    repository_id: str
    base: str
    operations: tuple[ApplyCommitDiff | ApplyCommitSeries | ApplyPatch | MergeCommit, ...]
    reference: str | None = None
    version: str = field(default="2", init=False)
    policy: str = field(default="git-apply-cached-3way-v1", init=False)

    def __post_init__(self) -> None:
        UniversePlan(self.repository_id, self.base, (), self.reference)
        if not isinstance(self.operations, tuple):
            raise HistoryError("Universe operations must be immutable sequences.")
        if len(self.operations) > 30:
            raise HistoryError("A universe supports at most 30 changes.")
        if any(
            isinstance(op, ApplyCommitSeries) and not isinstance(op.commits, tuple)
            for op in self.operations
        ):
            raise HistoryError("Universe operations must be immutable sequences.")
        expanded = sum(len(op.commits) if isinstance(op, ApplyCommitSeries) else 1
                       for op in self.operations)
        if expanded > 30:
            raise HistoryError("A universe supports at most 30 changes.")
        for operation in self.operations:
            if isinstance(operation, (ApplyCommitDiff, ApplyCommitSeries)):
                commits = ((operation,) if isinstance(operation, ApplyCommitDiff)
                           else operation.commits)
                if not commits:
                    raise HistoryError("A commit series must not be empty.")
                for commit in commits:
                    if not isinstance(commit, ApplyCommitDiff):
                        raise HistoryError("Invalid commit series operation.")
                    if isinstance(operation, ApplyCommitSeries) and isinstance(
                        commit, RevertCommitDiff
                    ):
                        raise HistoryError("Reverts must be top-level operations.")
                    UniversePlan(self.repository_id, self.base, (commit.commit,), self.reference,
                                 operation_mainlines=((1, commit.mainline),)
                                 if commit.mainline is not None else ())
            elif isinstance(operation, MergeCommit):
                UniversePlan(self.repository_id, self.base, (operation.commit,))
            elif isinstance(operation, ApplyPatch):
                if (not isinstance(operation.content, bytes)
                        or not 1 <= len(operation.content) <= 32768):
                    raise HistoryError("Patch size must be between 1 and 32768 bytes.")
                if operation.pull_request is not None and not isinstance(
                    operation.pull_request, PullRequestSource
                ):
                    raise HistoryError("Invalid pull request provenance.")
                if type(operation.squashed) is not bool or (
                    operation.squashed and operation.pull_request is None
                ):
                    raise HistoryError("A squashed PR patch requires pull request provenance.")
            else:
                raise HistoryError("Unsupported universe plan operation.")
        if len(self.canonical_bytes()) > 65536:
            raise HistoryError("Universe plan exceeds the size limit.")

    def canonical_bytes(self) -> bytes:
        operations: list[dict[str, object]] = []
        for op in self.operations:
            if isinstance(op, ApplyCommitDiff):
                item: dict[str, object] = {"kind": op.kind, "commit": op.commit}
                if op.mainline is not None:
                    item["mainline"] = op.mainline
            elif isinstance(op, MergeCommit):
                item = {"kind": op.kind, "commit": op.commit}
            elif isinstance(op, ApplyCommitSeries):
                item = {"kind": op.kind,
                        "commits": [{"commit": commit.commit,
                                     **({"mainline": commit.mainline}
                                        if commit.mainline is not None else {})}
                                    for commit in op.commits]}
            else:
                item = {"kind": op.kind,
                        "patch_base64": base64.b64encode(op.content).decode("ascii")}
                if op.pull_request is not None:
                    item["pull_request"] = asdict(op.pull_request)
            operations.append(item)
        data = {"version": self.version, "repository_id": self.repository_id, "base": self.base,
                "reference": self.reference, "operations": operations, "policy": self.policy}
        return json.dumps(data, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True).encode("ascii")

    @property
    def identity(self) -> str:
        return hashlib.sha256(self.canonical_bytes()).hexdigest()

    @classmethod
    def from_json(cls, payload: bytes) -> UniversePlanV2:
        if len(payload) > 65536:
            raise HistoryError("Universe plan exceeds the size limit.")

        def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise HistoryError("Duplicate universe plan field.")
                result[key] = value
            return result

        try:
            data = json.loads(payload, object_pairs_hook=unique)
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise HistoryError("Invalid universe plan JSON.") from exc
        if not isinstance(data, dict) or set(data) != {
            "version", "repository_id", "base", "reference", "operations", "policy"
        }:
            raise HistoryError("Invalid universe plan fields.")
        if data["version"] != "2" or data["policy"] != "git-apply-cached-3way-v1":
            raise HistoryError("Unsupported universe plan version or policy.")
        repo, base, reference, raw = (
            data["repository_id"], data["base"], data["reference"], data["operations"]
        )
        if (not isinstance(repo, str) or not isinstance(base, str)
                or (reference is not None and not isinstance(reference, str))
                or not isinstance(raw, list) or len(raw) > 30):
            raise HistoryError("Invalid universe plan values.")
        operations: list[ApplyCommitDiff | ApplyCommitSeries | ApplyPatch | MergeCommit] = []
        for item in raw:
            if not isinstance(item, dict):
                raise HistoryError("Invalid universe plan operation.")
            if (item.get("kind") in ("apply_commit_diff", "revert_commit_diff") and set(item) in (
                    {"kind", "commit"}, {"kind", "commit", "mainline"})
                    and isinstance(item.get("commit"), str)):
                parent = item.get("mainline")
                if "mainline" in item and (type(parent) is not int or not 1 <= parent <= 1000):
                    raise HistoryError("Invalid universe plan mainline.")
                operation_type = (RevertCommitDiff if item["kind"] == "revert_commit_diff"
                                  else ApplyCommitDiff)
                operations.append(operation_type(item["commit"], parent))
            elif (item.get("kind") == "merge_commit" and set(item) == {"kind", "commit"}
                    and isinstance(item.get("commit"), str)):
                operations.append(MergeCommit(item["commit"]))
            elif (item.get("kind") == "apply_commit_series"
                    and set(item) == {"kind", "commits"} and isinstance(item.get("commits"), list)):
                commits = []
                for raw_commit in item["commits"]:
                    if (not isinstance(raw_commit, dict) or set(raw_commit) not in (
                            {"commit"}, {"commit", "mainline"})
                            or not isinstance(raw_commit.get("commit"), str)):
                        raise HistoryError("Invalid commit series operation.")
                    parent = raw_commit.get("mainline")
                    if ("mainline" in raw_commit
                            and (type(parent) is not int or not 1 <= parent <= 1000)):
                        raise HistoryError("Invalid universe plan mainline.")
                    commits.append(ApplyCommitDiff(raw_commit["commit"], parent))
                operations.append(ApplyCommitSeries(tuple(commits)))
            elif ((item.get("kind") == "apply_patch"
                   or item.get("kind") == "apply_pull_request_patch"
                   or item.get("kind") == "apply_squashed_pull_request")
                    and set(item) == ({"kind", "patch_base64", "pull_request"}
                                     if item.get("kind") != "apply_patch"
                                     else {"kind", "patch_base64"})
                    and isinstance(item.get("patch_base64"), str)):
                try:
                    encoded = item["patch_base64"].encode("ascii")
                    decoded = base64.b64decode(encoded, validate=True)
                except (UnicodeError, ValueError, binascii.Error) as exc:
                    raise HistoryError("Invalid patch encoding.") from exc
                if base64.b64encode(decoded) != encoded:
                    raise HistoryError("Patch encoding must be canonical base64.")
                source = None
                if item["kind"] != "apply_patch":
                    raw_source = item["pull_request"]
                    if (not isinstance(raw_source, dict) or set(raw_source) != {
                            "provider", "verification", "owner", "repository", "number",
                            "base", "head"} or raw_source["provider"] != "github"
                            or raw_source["verification"] != "user_asserted"):
                        raise HistoryError("Invalid pull request provenance.")
                    source = PullRequestSource(raw_source["owner"], raw_source["repository"],
                                               raw_source["number"], raw_source["base"],
                                               raw_source["head"])
                squashed = item["kind"] == "apply_squashed_pull_request"
                operations.append(ApplyPatch(decoded, source, squashed=squashed))
            else:
                raise HistoryError("Invalid universe plan operation.")
        return cls(repo, base, tuple(operations), reference)


def load_universe_plan(payload: bytes) -> UniversePlan | UniversePlanV2:
    """Select a supported plan version; each parser verifies duplicate fields."""
    if len(payload) > 65536:
        raise HistoryError("Universe plan exceeds the size limit.")
    try:
        data = json.loads(payload)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise HistoryError("Invalid universe plan JSON.") from exc
    if not isinstance(data, dict):
        raise HistoryError("Invalid universe plan fields.")
    if data.get("version") == "1":
        return UniversePlan.from_json(payload)
    if data.get("version") == "2":
        return UniversePlanV2.from_json(payload)
    raise HistoryError("Unsupported universe plan version or policy.")


@dataclass(frozen=True)
class ConflictEntry:
    path: str
    stage: int
    mode: str
    oid: str


def _conflict_entries(raw: bytes) -> tuple[ConflictEntry, ...]:
    if not raw:
        return ()
    if not raw.endswith(b"\0"):
        raise HistoryError("Invalid conflict index output.")
    entries = []
    for record in raw[:-1].split(b"\0"):
        metadata, separator, path = record.partition(b"\t")
        match = re.fullmatch(rb"(100644|100755|120000|160000) ([a-f0-9]{40}) ([123])", metadata)
        if not separator or not path or match is None:
            raise HistoryError("Invalid conflict index entry.")
        mode, oid, stage = match.groups()
        try:
            decoded = path.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HistoryError("Non-UTF-8 conflict paths are unsupported.") from exc
        if len(decoded) > 4096 or any(part in {"", ".", ".."} for part in decoded.split("/")):
            raise HistoryError("Invalid conflict path.")
        entries.append(
            ConflictEntry(decoded, int(stage), mode.decode("ascii"), oid.decode("ascii"))
        )
    return tuple(sorted(entries, key=lambda entry: (entry.path, entry.stage)))


@dataclass(frozen=True)
class UniverseResult:
    plan_id: str
    plan: UniversePlan | UniversePlanV2
    status: str
    tree: str | None
    commit: str | None
    failed_operation: int | None
    limitation: str | None
    git_version: str
    reference_quality: str = "UNAVAILABLE_REFERENCE"
    objects_persisted: bool = False
    conflicts: tuple[ConflictEntry, ...] = ()
    failure_kind: str | None = None

    def to_portable(self) -> dict[str, object]:
        """Return a versioned result; the separately retained plan supplies inputs."""
        return {"version": "1", "plan_id": self.plan_id, "status": self.status,
                "tree": self.tree, "commit": self.commit,
                "failed_operation": self.failed_operation, "limitation": self.limitation,
                "git_version": self.git_version, "reference_quality": self.reference_quality,
                "objects_persisted": self.objects_persisted,
                "conflicts": [asdict(entry) for entry in self.conflicts],
                "failure_kind": self.failure_kind}


def _oid(raw: bytes) -> str:
    result = raw.decode("ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{40}", result):
        raise HistoryError("Git returned an invalid object ID.")
    return result


def construct_universe(
    repository: Path, plan: UniversePlan | UniversePlanV2, *, pack_path: Path | None = None,
    cancel: Event | None = None,
) -> UniverseResult:
    """Apply root, single-parent or selected merge-parent diffs to a private index.

    V2 plans may also merge two pinned histories without a checkout.
    Commit-diff replay of a merge commit requires an explicit parent.
    Shallow repositories fail closed.
    """
    try:
        return _construct_universe(repository, plan, pack_path=pack_path, cancel=cancel)
    except GitCancelled:
        return UniverseResult(
            plan.identity, plan, "cancelled", None, None, None,
            "Construction was cancelled; reference comparison is unavailable.", "unavailable",
            failure_kind="cancelled",
        )


def _construct_universe(
    repository: Path, plan: UniversePlan | UniversePlanV2, *,
    pack_path: Path | None, cancel: Event | None,
) -> UniverseResult:
    root = repository.resolve()
    if not root.is_dir():
        raise HistoryError("Repository directory is unavailable.")
    if pack_path is not None:
        if pack_path.resolve().is_relative_to(root) or pack_path.is_symlink():
            raise HistoryError("Pack destination must be outside the source repository.")
    deadline = time.monotonic() + 120

    def run(root: Path, *args: str, object_dir: Path | None = None,
            synthetic: bool = False, stdin_data: bytes | None = None) -> bytes:
        return _git(root, *args, object_dir=object_dir, synthetic=synthetic, deadline=deadline,
                    stdin_data=stdin_data, cancel=cancel)

    with _isolated_metadata(root, deadline=deadline, cancel=cancel) as (shadow, objects):
        version = run(shadow, "--version").decode("ascii", errors="replace").strip()
        match = re.match(r"git version (\d+)\.(\d+)", version)
        if match is None or tuple(map(int, match.groups())) < (2, 36):
            raise HistoryError("Git 2.36 or newer is required.")
        if run(shadow, "rev-parse", "--is-shallow-repository") == b"true\n":
            raise HistoryError("Universe construction is unavailable for shallow repositories.")
        run(shadow, "fsck", "--strict", "--full", "--no-reflogs", "--no-dangling",
             "--no-progress", object_dir=objects)
        base = _oid(run(shadow, "rev-parse", "--verify", "--end-of-options",
                         f"{plan.base}^{{commit}}", object_dir=objects))
        if base != plan.base:
            raise HistoryError("Base is not the requested commit.")
        reference_tree = None
        if plan.reference is not None:
            reference = _oid(run(shadow, "rev-parse", "--verify", "--end-of-options",
                                  f"{plan.reference}^{{commit}}", object_dir=objects))
            if reference != plan.reference:
                raise HistoryError("Reference is not the requested commit.")
            reference_tree = _oid(run(shadow, "rev-parse", "--verify", "--end-of-options",
                                       f"{reference}^{{tree}}", object_dir=objects))
        incomplete_quality = ("PARTIAL_REFERENCE" if reference_tree is not None
                              else "UNAVAILABLE_REFERENCE")
        run(shadow, "read-tree", base, object_dir=objects)
        current = base
        steps: list[tuple[int, ApplyCommitDiff | ApplyPatch | MergeCommit]] = []
        for index, item in enumerate(plan.operations):
            if isinstance(item, ApplyCommitSeries):
                steps.extend((index, commit) for commit in item.commits)
            else:
                steps.append((index, item))
        for index, operation in steps:
            apply_options = ("--reverse",) if isinstance(operation, RevertCommitDiff) else ()
            if time.monotonic() > deadline:
                return UniverseResult(
                    plan.identity, plan, "failed", None, None, index,
                    "Construction time budget exceeded.", version, incomplete_quality,
                    failure_kind="budget_exceeded",
                )
            if isinstance(operation, MergeCommit):
                incoming = _oid(run(shadow, "rev-parse", "--verify", "--end-of-options",
                                    f"{operation.commit}^{{commit}}", object_dir=objects))
                if incoming != operation.commit or incoming == current:
                    raise HistoryError("Select a distinct pinned merge commit.")
                raw = run(shadow, "merge-tree", "--write-tree", "--stdin", "-z", "--no-messages",
                          stdin_data=f"{current} {incoming}\n".encode("ascii"),
                          object_dir=objects)
                merge_status, _, payload = raw.partition(b"\0")
                oid, _, entries = payload.partition(b"\0")
                if not raw.endswith(b"\0") or merge_status not in (b"0", b"1"):
                    raise HistoryError("Git did not return a merge result.")
                tree = _oid(oid)
                if merge_status == b"0":
                    conflicts = _conflict_entries(entries.rstrip(b"\0") + b"\0") if (
                        entries.strip(b"\0")
                    ) else ()
                    return UniverseResult(
                        plan.identity, plan, "conflict", None, None, index,
                        "Git reported a three-way merge conflict.", version, incomplete_quality,
                        conflicts=conflicts, failure_kind="merge_conflict",
                    )
                current = _oid(run(shadow, "commit-tree", tree, "-p", current, "-p", incoming,
                                    "-m", f"Merge {incoming}", object_dir=objects, synthetic=True))
                run(shadow, "read-tree", tree, object_dir=objects)
                continue
            if isinstance(operation, ApplyPatch):
                patch = operation.content
                description = "patch " + hashlib.sha256(patch).hexdigest()
            else:
                change = operation.commit
                parents = run(shadow, "rev-list", "--parents", "--max-count=1", change,
                              object_dir=objects).decode("ascii").split()
                if not parents or any(not re.fullmatch(r"[a-f0-9]{40}", oid) for oid in parents):
                    raise HistoryError("Invalid or unavailable change commit.")
                parent = operation.mainline
                if len(parents) == 1 and parent is None:
                    diff_base = ("--root", parents[0])
                elif len(parents) == 2 and parent is None:
                    diff_base = (parents[1], parents[0])
                elif len(parents) > 2 and parent is not None and parent < len(parents):
                    diff_base = (parents[parent], parents[0])
                else:
                    return UniverseResult(
                        plan.identity, plan, "unsupported", None, None, index,
                        "Merges require a valid explicit mainline; "
                        "other changes must not specify one.",
                        version, incomplete_quality,
                        failure_kind="unsupported_operation",
                    )
                patch = run(shadow, "diff-tree", "--binary", "--full-index", "--no-renames",
                            "--no-ext-diff", "--no-textconv", "-r", "-p", "--no-commit-id",
                            *diff_base, object_dir=objects)
                description = f"revert {change}" if apply_options else change
            if patch:
                patch_file = shadow / "universe.patch"
                patch_file.write_bytes(patch)
                try:
                    run(shadow, "apply", "--cached", "--3way", *apply_options,
                        "--", str(patch_file), object_dir=objects)
                except GitCancelled:
                    raise
                except (GitTimeout, GitOutputLimit) as exc:
                    exhausted = time.monotonic() >= deadline
                    failure = ("budget_exceeded" if exhausted else
                               "git_timeout" if isinstance(exc, GitTimeout) else "git_output_limit")
                    return UniverseResult(
                        plan.identity, plan, "failed", None, None, index,
                        "Git apply exceeded a time or output limit.", version, incomplete_quality,
                        failure_kind=failure,
                    )
                except HistoryError:
                    if time.monotonic() >= deadline:
                        return UniverseResult(
                            plan.identity, plan, "failed", None, None, index,
                            "Construction time budget exceeded.", version, incomplete_quality,
                            failure_kind="budget_exceeded",
                        )
                    unmerged = run(shadow, "ls-files", "--unmerged", "-z", object_dir=objects)
                    conflicts = _conflict_entries(unmerged)
                    status = "conflict" if conflicts else "failed"
                    return UniverseResult(
                        plan.identity, plan, status, None, None, index,
                        "Commit diff could not be applied.", version, incomplete_quality,
                        conflicts=conflicts,
                        failure_kind="index_conflict" if conflicts else "apply_failure_unknown",
                    )
            tree = _oid(run(shadow, "write-tree", object_dir=objects))
            current = _oid(run(shadow, "commit-tree", tree, "-p", current, "-m",
                                f"Replay {description}", object_dir=objects, synthetic=True))
        tree = _oid(run(shadow, "rev-parse", "--verify", "--end-of-options",
                         f"{current}^{{tree}}", object_dir=objects))
        quality = ("UNAVAILABLE_REFERENCE" if reference_tree is None else
                   "EXACT_TREE_MATCH" if tree == reference_tree else
                   "RECONSTRUCTED_WITH_LIMITATIONS")
        limitation = "Synthetic objects are temporary; runtime behavior is not tested."
        if quality == "RECONSTRUCTED_WITH_LIMITATIONS":
            limitation = "Selected reference tree differs. " + limitation
        if pack_path is not None:
            # Export only the constructed commit and its reachable objects, not other refs.
            pack = run(shadow, "pack-objects", "--revs", "--stdout", object_dir=objects,
                       stdin_data=(current + "\n").encode("ascii"))
            if not pack.startswith(b"PACK") or len(pack) < 32:
                raise HistoryError("Invalid universe pack.")
            if hashlib.sha1(pack[:-20], usedforsecurity=False).digest() != pack[-20:]:
                raise HistoryError("Universe pack checksum mismatch.")
            created = False
            try:
                if cancel is not None and cancel.is_set():
                    raise GitCancelled("Pack export cancelled.")
                with pack_path.open("xb") as output:
                    created = True
                    output.write(pack)
                    output.flush()
                    os.fsync(output.fileno())
                if time.monotonic() >= deadline:
                    raise HistoryError("Construction time budget exceeded.")
                if cancel is not None and cancel.is_set():
                    raise GitCancelled("Pack export cancelled.")
            except GitCancelled:
                if created:
                    pack_path.unlink(missing_ok=True)
                raise
            except (OSError, HistoryError) as exc:
                if created:
                    pack_path.unlink(missing_ok=True)
                raise HistoryError("Unable to persist universe pack.") from exc
            limitation = "Git objects exported to a bounded pack; runtime behavior is not tested."
            if quality == "RECONSTRUCTED_WITH_LIMITATIONS":
                limitation = "Selected reference tree differs. " + limitation
        if pack_path is None and cancel is not None and cancel.is_set():
            raise GitCancelled("Universe construction cancelled.")
        return UniverseResult(
            plan.identity, plan, "constructed", tree, current, None, limitation, version, quality,
            objects_persisted=pack_path is not None,
        )
