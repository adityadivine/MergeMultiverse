"""Bounded public GitHub repository metadata; no credentials or Git transport."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime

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
import base64, json, sys, urllib.error, urllib.request
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
try:
    request_data = json.load(sys.stdin)
    url = "https://api.github.com/repos/" + request_data["owner"] + "/" + request_data["name"]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(url, headers={"User-Agent": "MergeMultiverse/0.1",
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with opener.open(request, timeout=10) as response:
            data = response.read(2 * 1024 * 1024 + 1)
            if len(data) > 2 * 1024 * 1024:
                result = {"error": "oversized"}
            else:
                result = {"body": base64.b64encode(data).decode("ascii")}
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


def _decode_response(owner: str, name: str, response: bytes) -> PublicRepository:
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
        payload = json.loads(data)
        if not isinstance(payload, dict):
            raise ValueError("Invalid metadata")
        identity = payload.get("id")
        branch = payload.get("default_branch")
        archived = payload.get("archived")
        full_name = payload.get("full_name")
        if (type(identity) is not int or identity < 1 or not isinstance(branch, str)
                or not 1 <= len(branch) <= 255 or any(ord(c) < 32 for c in branch)
                or type(archived) is not bool or not isinstance(full_name, str)
                or full_name.casefold() != f"{owner}/{name}".casefold()):
            raise ValueError("Invalid metadata")
    except (ValueError, KeyError, TypeError, binascii.Error, RecursionError) as exc:
        raise GitHubError("GitHub returned invalid repository metadata.") from exc
    return PublicRepository(owner, name, identity, branch, archived,
                            f"https://github.com/{owner}/{name}", datetime.now(UTC).isoformat())


def public_repository(owner: str, name: str) -> PublicRepository:
    """Fetch a bounded, public repository description from the fixed GitHub API host."""
    _validate_names(owner, name)
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL")
    environment = {key: os.environ[key] for key in allowed if key in os.environ}
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-c", _FETCH],
            input=json.dumps({"owner": owner, "name": name}).encode(),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=environment,
            timeout=15, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitHubError("GitHub metadata request failed or timed out.") from exc
    if result.returncode or len(result.stdout) > 3 * MAX_RESPONSE:
        raise GitHubError("GitHub metadata request failed.")
    return _decode_response(owner, name, result.stdout)
