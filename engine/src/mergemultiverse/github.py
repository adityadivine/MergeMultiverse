"""Bounded GitHub metadata with opt-in credentials and no Git transport."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from urllib.parse import quote, urlencode

from mergemultiverse.object_cache import ObjectCache

MAX_RESPONSE = 2 * 1024 * 1024


class GitHubError(Exception):
    """Safe diagnostic for public GitHub metadata lookup."""


@dataclass(frozen=True)
class PublicRepository:
    owner: str
    name: str
    github_id: int
    default_branch: str
    archived: bool
    source_url: str
    retrieved_at: str


# This fixed program runs in an isolated Python subprocess. It never executes the
# returned data, follows redirects, uses proxies, or accepts an arbitrary URL.
_FETCH = r'''
import base64, json, re, sys, urllib.error, urllib.parse, urllib.request
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
try:
    request_data = json.load(sys.stdin)
    url = "https://api.github.com/repos/" + request_data["owner"] + "/" + request_data["name"]
    if request_data.get("operation") == "blob":
        url += "/git/blobs/" + request_data["sha"]
    elif request_data.get("operation") == "tree":
        url += "/git/trees/" + request_data["sha"]
    elif request_data.get("operation") == "commit":
        url += "/git/commits/" + request_data["sha"]
    elif request_data.get("operation") == "history":
        url += "/commits?" + urllib.parse.urlencode({"sha": request_data["sha"],
            "per_page": request_data["limit"], "page": request_data["page"]})
    elif request_data.get("operation") == "pulls":
        url += "/commits/" + request_data["sha"] + "/pulls?per_page=30"
    elif request_data.get("operation") == "resolve":
        url += "/commits/" + urllib.parse.quote(request_data["ref"], safe="")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    headers = {"User-Agent": "MergeMultiverse/0.1",
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if request_data.get("token") is not None:
        headers["Authorization"] = "Bearer " + request_data["token"]
    request = urllib.request.Request(url, headers=headers)
    try:
        with opener.open(request, timeout=10) as response:
            data = response.read(2 * 1024 * 1024 + 1)
            if len(data) > 2 * 1024 * 1024:
                result = {"error": "oversized"}
            else:
                links = response.headers.get("Link", "")
                has_next = bool(re.search(r'<[^>]+>;\s*rel="next"', links))
                result = {"body": base64.b64encode(data).decode("ascii"), "has_next": has_next}
    except urllib.error.HTTPError as exc:
        result = {"error": "rate_limited" if exc.code == 429 or
            (exc.code == 403 and exc.headers.get("X-RateLimit-Remaining") == "0") else "http",
            "status": exc.code}
except Exception:
    result = {"error": "network"}
print(json.dumps(result, separators=(",", ":")))
'''


def _validate_names(owner: str, name: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", owner):
        raise GitHubError("Invalid GitHub owner.")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", name) or name in {".", ".."}:
        raise GitHubError("Invalid GitHub repository name.")


def _decode_envelope(response: bytes) -> tuple[bytes, bool]:
    try:
        envelope = json.loads(response)
        if not isinstance(envelope, dict):
            raise ValueError("Invalid envelope")
        error = envelope.get("error")
        if error == "rate_limited":
            raise GitHubError("GitHub rate limit reached; retry after the limit resets.")
        if error == "http":
            raise GitHubError("GitHub could not provide public repository metadata.")
        if error == "oversized":
            raise GitHubError("GitHub metadata exceeded the size limit.")
        if error is not None:
            raise GitHubError("GitHub metadata request failed.")
        data = base64.b64decode(envelope["body"], validate=True)
        if len(data) > MAX_RESPONSE:
            raise GitHubError("GitHub metadata exceeded the size limit.")
        has_next = envelope.get("has_next", False)
        if type(has_next) is not bool:
            raise ValueError("Invalid pagination")
        return data, has_next
    except (ValueError, KeyError, TypeError, binascii.Error, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid repository metadata.") from exc


def _decode_response(owner: str, name: str, response: bytes) -> PublicRepository:
    try:
        data, _ = _decode_envelope(response)
        payload = json.loads(data)
        if not isinstance(payload, dict):
            raise ValueError("Invalid metadata")
        identity = payload.get("id")
        branch = payload.get("default_branch")
        archived = payload.get("archived")
        full_name = payload.get("full_name")
        if (type(identity) is not int or not 1 <= identity <= 2**63 - 1
                or not isinstance(branch, str)
                or not 1 <= len(branch) <= 255 or any(ord(c) < 32 for c in branch)
                or type(archived) is not bool or not isinstance(full_name, str)
                or full_name.casefold() != f"{owner}/{name}".casefold()):
            raise ValueError("Invalid metadata")
    except (ValueError, KeyError, TypeError, binascii.Error, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid repository metadata.") from exc
    return PublicRepository(owner, name, identity, branch, archived,
                            f"https://github.com/{owner}/{name}", datetime.now(UTC).isoformat())


def _validate_token(token: str | None) -> None:
    if token is not None and not re.fullmatch(r"[A-Za-z0-9_.-]{20,1024}", token):
        raise GitHubError("GitHub token format is invalid.")


def _assert_no_token(token: str | None, *values: str) -> None:
    if token is not None and any(token in value for value in values):
        raise GitHubError("GitHub returned potentially sensitive metadata.")


def _fetch(request: dict[str, str | int], token: str | None = None) -> bytes:
    _validate_token(token)
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL")
    environment = {key: os.environ[key] for key in allowed if key in os.environ}
    payload = dict(request)
    if token is not None:
        payload["token"] = token
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-c", _FETCH],
            input=json.dumps(payload).encode(),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=environment,
            timeout=15, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitHubError("GitHub metadata request failed or timed out.") from exc
    if result.returncode or len(result.stdout) > 3 * MAX_RESPONSE:
        raise GitHubError("GitHub metadata request failed.")
    return result.stdout


def public_repository(owner: str, name: str, token: str | None = None) -> PublicRepository:
    """Fetch a bounded repository description from the fixed GitHub API host."""
    _validate_names(owner, name)
    result = _decode_response(owner, name, _fetch({"owner": owner, "name": name}, token))
    _assert_no_token(token, result.owner, result.name, result.default_branch, result.source_url,
                     str(result.github_id), result.retrieved_at)
    return result


@dataclass(frozen=True)
class PublicCommit:
    oid: str
    parents: tuple[str, ...]
    committed_at: str


@dataclass(frozen=True)
class PublicHistoryPage:
    pinned_commit: str
    page: int
    commits: tuple[PublicCommit, ...]
    next_page: int | None
    coverage: str
    source_url: str
    retrieved_at: str


def _decode_history(
    owner: str, name: str, sha: str, page: int, limit: int, response: bytes,
) -> PublicHistoryPage:
    try:
        data, has_next = _decode_envelope(response)
        payload = json.loads(data)
        if not isinstance(payload, list) or len(payload) > limit:
            raise ValueError("Invalid page")
        commits: list[PublicCommit] = []
        seen: set[str] = set()
        for item in payload:
            if not isinstance(item, dict):
                raise ValueError("Invalid commit")
            oid = item.get("sha")
            parents = item.get("parents")
            commit_data = item.get("commit")
            if not isinstance(oid, str) or not re.fullmatch(r"[a-f0-9]{40}", oid):
                raise ValueError("Invalid commit ID")
            if oid in seen or not isinstance(parents, list) or len(parents) > 1000:
                raise ValueError("Invalid parents")
            parent_ids: list[str] = []
            for parent in parents:
                parent_id = parent.get("sha") if isinstance(parent, dict) else None
                if not isinstance(parent_id, str) or not re.fullmatch(r"[a-f0-9]{40}", parent_id):
                    raise ValueError("Invalid parent")
                parent_ids.append(parent_id)
            committer = commit_data.get("committer") if isinstance(commit_data, dict) else None
            date = committer.get("date") if isinstance(committer, dict) else None
            if not isinstance(date, str) or len(date) > 64:
                raise ValueError("Invalid timestamp")
            parsed = datetime.fromisoformat(date.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("Timestamp lacks timezone")
            commits.append(PublicCommit(oid, tuple(parent_ids), date))
            seen.add(oid)
        if page == 1 and (not commits or commits[0].oid != sha):
            raise ValueError("Pinned commit mismatch")
        more = has_next or len(commits) == limit
        next_page = page + 1 if more and page < 1000 else None
        coverage = "page_limit" if more and next_page is None else (
            "partial" if more else "end_of_history"
        )
    except (ValueError, TypeError, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid commit history.") from exc
    query = urlencode({"sha": sha, "per_page": limit, "page": page})
    url = f"https://api.github.com/repos/{owner}/{name}/commits?{query}"
    return PublicHistoryPage(sha, page, tuple(commits), next_page, coverage, url,
                             datetime.now(UTC).isoformat())


def public_history(
    owner: str, name: str, sha: str, page: int = 1, limit: int = 30,
    token: str | None = None,
) -> PublicHistoryPage:
    """Fetch one bounded page anchored to an exact public GitHub commit."""
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 commit ID.")
    if type(page) is not int or not 1 <= page <= 1000:
        raise GitHubError("Page must be between 1 and 1000.")
    if type(limit) is not int or not 1 <= limit <= 30:
        raise GitHubError("Page size must be between 1 and 30.")
    response = _fetch({"operation": "history", "owner": owner, "name": name,
                       "sha": sha, "page": page, "limit": limit}, token)
    result = _decode_history(owner, name, sha, page, limit, response)
    values = [result.pinned_commit, result.coverage, result.source_url, result.retrieved_at]
    for item in result.commits:
        values.extend((item.oid, item.committed_at, *item.parents))
    _assert_no_token(token, *values)
    return result


@dataclass(frozen=True)
class PublicDefaultCommit:
    branch: str
    commit: str
    metadata_retrieved_at: str
    retrieved_at: str
    source_url: str


def public_default_commit(
    owner: str, name: str, token: str | None = None,
) -> PublicDefaultCommit:
    """Resolve the observed public default branch to a commit without fallback."""
    metadata = public_repository(owner, name, token)
    branch = metadata.default_branch
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._/-]{0,254}", branch)
            or ".." in branch or any(part in {"", ".", ".."} for part in branch.split("/"))
            or branch.endswith((".", ".lock"))):
        raise GitHubError("Default branch name is not supported.")
    response = _fetch({"operation": "resolve", "owner": owner, "name": name, "ref": branch}, token)
    try:
        data, _ = _decode_envelope(response)
        payload = json.loads(data)
        commit = payload.get("sha") if isinstance(payload, dict) else None
        if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
            raise ValueError("Invalid commit")
    except (ValueError, TypeError, RecursionError) as exc:
        raise GitHubError("GitHub returned an invalid default-branch commit.") from exc
    url = f"https://api.github.com/repos/{owner}/{name}/commits/{quote(branch, safe='')}"
    result = PublicDefaultCommit(branch, commit, metadata.retrieved_at,
                                 datetime.now(UTC).isoformat(), url)
    _assert_no_token(token, result.branch, result.commit, result.source_url,
                     result.metadata_retrieved_at, result.retrieved_at)
    return result

@dataclass(frozen=True)
class CommitPullRequests:
    commit: str
    numbers: tuple[int, ...]
    may_have_more: bool
    source_url: str
    retrieved_at: str


def commit_pull_requests(
    owner: str, name: str, sha: str, token: str | None = None,
) -> CommitPullRequests:
    """Return GitHub's first page of pull request associations for a pinned commit."""
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 commit ID.")
    response = _fetch({"operation": "pulls", "owner": owner, "name": name, "sha": sha}, token)
    data, has_next = _decode_envelope(response)
    try:
        payload = json.loads(data)
        if not isinstance(payload, list) or len(payload) > 30:
            raise ValueError("Invalid association page")
        numbers: set[int] = set()
        for item in payload:
            number = item.get("number") if isinstance(item, dict) else None
            base = item.get("base") if isinstance(item, dict) else None
            repo = base.get("repo") if isinstance(base, dict) else None
            identity = repo.get("full_name") if isinstance(repo, dict) else None
            if (type(number) is not int or not 1 <= number <= 2**31 - 1
                    or not isinstance(identity, str)
                    or identity.casefold() != f"{owner}/{name}".casefold()):
                raise ValueError("Invalid pull request association")
            numbers.add(number)
    except (ValueError, TypeError, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid pull request associations.") from exc
    url = f"https://api.github.com/repos/{owner}/{name}/commits/{sha}/pulls?per_page=30"
    retrieved = datetime.now(UTC).isoformat()
    _assert_no_token(token, sha, url, retrieved)
    return CommitPullRequests(sha, tuple(sorted(numbers)), has_next or len(payload) == 30,
                              url, retrieved)


class PublicHistoryCache:
    """Explicit, process-local cache of anonymous, validated pinned history pages.

    No credentials, persistent files or moving refs are cached. Retrieval timestamps
    retain their original meaning. Instances are intended for a single caller.
    """

    def __init__(self, capacity: int = 32, ttl_seconds: int = 60) -> None:
        if type(capacity) is not int or not 1 <= capacity <= 128:
            raise GitHubError("Cache capacity must be between 1 and 128.")
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 300:
            raise GitHubError("Cache TTL must be between 1 and 300 seconds.")
        self._capacity = capacity
        self._ttl = ttl_seconds
        self._entries: dict[
            tuple[str, str, str, int, int], tuple[float, PublicHistoryPage]
        ] = {}

    def history(
        self, owner: str, name: str, sha: str, page: int = 1, limit: int = 30,
    ) -> PublicHistoryPage:
        _validate_names(owner, name)
        if not re.fullmatch(r"[a-f0-9]{40}", sha):
            raise GitHubError("Select a full lowercase SHA-1 commit ID.")
        if type(page) is not int or not 1 <= page <= 1000:
            raise GitHubError("Page must be between 1 and 1000.")
        if type(limit) is not int or not 1 <= limit <= 30:
            raise GitHubError("Page size must be between 1 and 30.")
        key = (owner, name, sha, page, limit)
        cached = self._entries.pop(key, None)
        if cached is not None and monotonic() < cached[0]:
            self._entries[key] = cached
            return cached[1]
        result = public_history(owner, name, sha, page, limit)
        if len(self._entries) >= self._capacity:
            del self._entries[next(iter(self._entries))]
        self._entries[key] = (monotonic() + self._ttl, result)
        return result

    def clear(self) -> None:
        """Discard all retained observations."""
        self._entries.clear()


@dataclass(frozen=True)
class PublicCommitTree:
    commit: str
    tree: str
    parents: tuple[str, ...]
    source_url: str
    retrieved_at: str


def public_commit_tree(
    owner: str, name: str, sha: str, token: str | None = None,
) -> PublicCommitTree:
    """Resolve immutable Git object metadata without downloading or executing files."""
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 commit ID.")
    response = _fetch({"operation": "commit", "owner": owner, "name": name, "sha": sha}, token)
    data, _ = _decode_envelope(response)
    try:
        payload = json.loads(data)
        if not isinstance(payload, dict) or payload.get("sha") != sha:
            raise ValueError("Commit identity mismatch")
        tree = payload.get("tree")
        tree_id = tree.get("sha") if isinstance(tree, dict) else None
        parents = payload.get("parents")
        if not isinstance(tree_id, str) or not re.fullmatch(r"[a-f0-9]{40}", tree_id):
            raise ValueError("Invalid tree")
        if not isinstance(parents, list) or len(parents) > 1000:
            raise ValueError("Invalid parents")
        ids: list[str] = []
        for parent in parents:
            oid = parent.get("sha") if isinstance(parent, dict) else None
            if not isinstance(oid, str) or not re.fullmatch(r"[a-f0-9]{40}", oid):
                raise ValueError("Invalid parent")
            ids.append(oid)
    except (ValueError, TypeError, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid Git commit metadata.") from exc
    url = f"https://api.github.com/repos/{owner}/{name}/git/commits/{sha}"
    retrieved = datetime.now(UTC).isoformat()
    _assert_no_token(token, sha, tree_id, *ids, url, retrieved)
    return PublicCommitTree(sha, tree_id, tuple(ids), url, retrieved)


@dataclass(frozen=True)
class RemoteTreeEntry:
    path: str
    mode: str
    kind: str
    oid: str


@dataclass(frozen=True)
class RemoteTree:
    oid: str
    entries: tuple[RemoteTreeEntry, ...]
    truncated: bool
    source_url: str
    retrieved_at: str


def public_tree(
    owner: str, name: str, sha: str, token: str | None = None,
) -> RemoteTree:
    """Read one bounded, nonrecursive tree listing; never materialize paths."""
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 tree ID.")
    response = _fetch({"operation": "tree", "owner": owner, "name": name, "sha": sha}, token)
    data, _ = _decode_envelope(response)
    try:
        payload = json.loads(data)
        if not isinstance(payload, dict) or payload.get("sha") != sha:
            raise ValueError("Tree identity mismatch")
        entries = payload.get("tree")
        truncated = payload.get("truncated")
        if not isinstance(entries, list) or len(entries) > 10000 or type(truncated) is not bool:
            raise ValueError("Invalid tree listing")
        modes = {"040000": "tree", "100644": "blob", "100755": "blob",
                 "120000": "blob", "160000": "commit"}
        result: list[RemoteTreeEntry] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Invalid entry")
            path, mode, kind, oid = (entry.get(k) for k in ("path", "mode", "type", "sha"))
            if (not isinstance(path, str) or not 1 <= len(path) <= 4096
                    or path in {".", ".."} or "/" in path or "\\" in path
                    or any(ord(c) < 32 for c in path) or path in seen
                    or not isinstance(mode, str) or modes.get(mode) != kind
                    or mode not in modes or not isinstance(kind, str)
                    or not isinstance(oid, str) or not re.fullmatch(r"[a-f0-9]{40}", oid)):
                raise ValueError("Invalid tree entry")
            seen.add(path)
            result.append(RemoteTreeEntry(path, mode, kind, oid))
    except (ValueError, TypeError, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid tree metadata.") from exc
    url = f"https://api.github.com/repos/{owner}/{name}/git/trees/{sha}"
    retrieved = datetime.now(UTC).isoformat()
    _assert_no_token(token, sha, url, retrieved)
    for item in result:
        _assert_no_token(token, item.path, item.mode, item.kind, item.oid)
    return RemoteTree(sha, tuple(result), truncated, url, retrieved)


def public_verified_blob(owner: str, name: str, sha: str) -> bytes:
    """Acquire one anonymous Git blob and verify its canonical object identity.

    The returned bytes are untrusted data, never executed or written to a path.
    Authenticated blob acquisition is intentionally unsupported.
    """
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 blob ID.")
    data, _ = _decode_envelope(
        _fetch({"operation": "blob", "owner": owner, "name": name, "sha": sha})
    )
    try:
        payload = json.loads(data)
        if (not isinstance(payload, dict) or payload.get("sha") != sha
                or payload.get("encoding") != "base64"):
            raise ValueError("Invalid blob identity")
        size = payload.get("size")
        encoded = payload.get("content")
        if (type(size) is not int or not 0 <= size <= 1024 * 1024
                or not isinstance(encoded, str)):
            raise ValueError("Invalid blob size")
        blob = base64.b64decode(encoded.replace("\n", ""), validate=True)
        if len(blob) != size:
            raise ValueError("Blob size mismatch")
        header = f"blob {size}\0".encode("ascii")
        if hashlib.sha1(header + blob, usedforsecurity=False).hexdigest() != sha:
            raise ValueError("Blob hash mismatch")
        return blob
    except (ValueError, TypeError, binascii.Error, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid or oversized blob data.") from exc


def public_verified_tree(owner: str, name: str, sha: str) -> RemoteTree:
    """Verify a complete anonymous tree against its canonical Git object ID."""
    tree = public_tree(owner, name, sha)
    if tree.truncated:
        raise GitHubError("Cannot verify a truncated Git tree.")
    try:
        entries = sorted(tree.entries, key=lambda item: item.path.encode("utf-8")
                         + (b"/" if item.kind == "tree" else b""))
        raw = b"".join(
            item.mode.lstrip("0").encode("ascii") + b" " + item.path.encode("utf-8")
            + b"\0" + bytes.fromhex(item.oid)
            for item in entries
        )
    except (ValueError, UnicodeError) as exc:
        raise GitHubError("Cannot reconstruct canonical Git tree bytes.") from exc
    header = f"tree {len(raw)}\0".encode("ascii")
    if hashlib.sha1(header + raw, usedforsecurity=False).hexdigest() != sha:
        raise GitHubError("Git tree object hash mismatch.")
    return tree


def _cached_tree(oid: str, raw: bytes) -> RemoteTree:
    """Decode a verified canonical tree without materializing filesystem paths."""
    modes = {b"40000": ("040000", "tree"), b"100644": ("100644", "blob"),
             b"100755": ("100755", "blob"), b"120000": ("120000", "blob"),
             b"160000": ("160000", "commit")}
    entries: list[RemoteTreeEntry] = []
    seen: set[str] = set()
    position = 0
    try:
        while position < len(raw):
            space = raw.index(b" ", position)
            end = raw.index(b"\0", space + 1)
            mode, kind = modes[raw[position:space]]
            path = raw[space + 1:end].decode("utf-8")
            if (not 1 <= len(path) <= 4096 or path in {".", ".."}
                    or "/" in path or "\\" in path or any(ord(c) < 32 for c in path)
                    or path in seen or end + 21 > len(raw) or len(entries) >= 10000):
                raise ValueError("Invalid cached tree entry")
            seen.add(path)
            entries.append(RemoteTreeEntry(path, mode, kind, raw[end + 1:end + 21].hex()))
            position = end + 21
    except (ValueError, KeyError, UnicodeError) as exc:
        raise GitHubError("Invalid cached tree representation.") from exc
    return RemoteTree(oid, tuple(entries), False, "", "")


@dataclass(frozen=True)
class VerifiedSnapshot:
    root_tree: str
    trees: tuple[RemoteTree, ...]
    blobs: tuple[tuple[str, bytes], ...]
    total_blob_bytes: int


def acquire_verified_snapshot(
    owner: str, name: str, tree_sha: str, *, cache: ObjectCache | None = None,
) -> VerifiedSnapshot:
    """Acquire a small verified tree closure in memory, without checkout.

    Gitlinks are recorded in trees but their external repositories are not fetched.
    A failure returns no partial snapshot.
    """
    deadline = monotonic() + 60
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", tree_sha):
        raise GitHubError("Select a full lowercase SHA-1 tree ID.")
    pending = [tree_sha]
    queued = {tree_sha}
    trees: dict[str, RemoteTree] = {}
    blobs: dict[str, bytes] = {}
    total = 0
    requests = 0

    def budget() -> None:
        nonlocal requests
        if requests >= 32 or monotonic() >= deadline:
            raise GitHubError("Remote snapshot acquisition budget exceeded.")
        requests += 1

    while pending:
        oid = pending.pop()
        if oid in trees:
            continue
        budget()
        cached_tree = cache.get("tree", oid) if cache is not None else None
        if cached_tree is None:
            tree = public_verified_tree(owner, name, oid)
            if cache is not None:
                entries = sorted(
                    tree.entries, key=lambda item: item.path.encode("utf-8")
                    + (b"/" if item.kind == "tree" else b""),
                )
                raw = b"".join(
                    item.mode.lstrip("0").encode("ascii") + b" " + item.path.encode("utf-8")
                    + b"\0" + bytes.fromhex(item.oid)
                    for item in entries
                )
                cache.put("tree", oid, raw)
        else:
            tree = _cached_tree(oid, cached_tree)
        trees[oid] = tree
        for entry in tree.entries:
            if entry.kind == "tree":
                if entry.oid not in queued:
                    if len(queued) >= 10000:
                        raise GitHubError("Remote snapshot tree queue limit exceeded.")
                    queued.add(entry.oid)
                    pending.append(entry.oid)
            elif entry.kind == "blob" and entry.oid not in blobs:
                budget()
                cached = cache.get("blob", entry.oid) if cache is not None else None
                if cached is None:
                    blob = public_verified_blob(owner, name, entry.oid)
                    if cache is not None:
                        cache.put("blob", entry.oid, blob)
                else:
                    blob = cached
                total += len(blob)
                if total > 8 * 1024 * 1024:
                    raise GitHubError("Remote snapshot byte budget exceeded.")
                blobs[entry.oid] = blob
        if len(pending) > 10000:
            raise GitHubError("Remote snapshot tree queue limit exceeded.")
    if monotonic() >= deadline:
        raise GitHubError("Remote snapshot acquisition budget exceeded.")
    return VerifiedSnapshot(tree_sha, tuple(trees.values()), tuple(blobs.items()), total)


@dataclass(frozen=True)
class RemoteAncestry:
    head: str
    commits: tuple[PublicCommitTree, ...]
    unresolved: tuple[str, ...]
    complete: bool


def acquire_remote_ancestry(owner: str, name: str, sha: str) -> RemoteAncestry:
    """Traverse bounded API commit metadata; not verified raw commit objects."""
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 commit ID.")
    deadline = monotonic() + 60
    pending = deque([sha])
    queued = {sha}
    commits: dict[str, PublicCommitTree] = {}
    while pending and len(commits) < 32 and monotonic() < deadline:
        oid = pending.popleft()
        commit = public_commit_tree(owner, name, oid)
        commits[oid] = commit
        for parent in commit.parents:
            if parent not in queued:
                queued.add(parent)
                pending.append(parent)
    return RemoteAncestry(sha, tuple(commits.values()), tuple(pending), not pending)


def verify_raw_commit(sha: str, raw: bytes) -> bytes:
    """Validate canonical commit identity without interpreting or executing content."""
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 commit ID.")
    if len(raw) > 1024 * 1024:
        raise GitHubError("Git commit object exceeded the size limit.")
    header = f"commit {len(raw)}\0".encode("ascii")
    if hashlib.sha1(header + raw, usedforsecurity=False).hexdigest() != sha:
        raise GitHubError("Git commit object hash mismatch.")
    return raw


def _public_verified_commit(
    owner: str, name: str, sha: str, *, signed_only: bool,
) -> bytes:
    """Reconstruct supported signed commits; reject unverifiable representations.

    GitHub exposes a signed payload and signature for some commits, not a
    general raw-object endpoint. Object identity is not signature validation.
    """
    _validate_names(owner, name)
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise GitHubError("Select a full lowercase SHA-1 commit ID.")
    data, _ = _decode_envelope(
        _fetch({"operation": "commit", "owner": owner, "name": name, "sha": sha})
    )
    try:
        obj = json.loads(data)
        if not isinstance(obj, dict) or obj.get("sha") != sha:
            raise ValueError("Commit identity mismatch")
        verification = obj.get("verification")
        if not signed_only and not (
            isinstance(verification, dict) and verification.get("signature")
        ):
            from mergemultiverse.unsigned_commit import reconstruct_unsigned_commit

            return reconstruct_unsigned_commit(sha, obj)
        if not isinstance(verification, dict):
            raise ValueError("Missing verification payload")
        payload = verification.get("payload")
        signature = verification.get("signature")
        if not isinstance(payload, str) or not isinstance(signature, str):
            raise ValueError("Missing signed representation")
        headers, separator, message = payload.partition("\n\n")
        if not separator or not headers.startswith("tree ") or not signature:
            raise ValueError("Unsupported signed representation")
        folded = "\n ".join(signature.rstrip("\n").split("\n"))
        raw = (headers + "\ngpgsig " + folded + "\n\n" + message).encode("utf-8")
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise GitHubError("Raw commit representation unavailable.") from exc
    return verify_raw_commit(sha, raw)


def public_verified_signed_commit(owner: str, name: str, sha: str) -> bytes:
    """Acquire a supported signed commit, verifying its object identity."""
    return _public_verified_commit(owner, name, sha, signed_only=True)


def public_verified_commit(owner: str, name: str, sha: str) -> bytes:
    """Acquire a reconstructable signed or unsigned commit anonymously."""
    return _public_verified_commit(owner, name, sha, signed_only=False)
