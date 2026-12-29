import hashlib

import pytest

from mergemultiverse.github import GitHubError
from mergemultiverse.unsigned_commit import reconstruct_unsigned_commit


def payload(sha: str) -> dict[str, object]:
    identity = {
        "name": "Developer",
        "email": "dev@example.com",
        "date": "1970-01-01T00:00:00Z",
    }
    return {
        "sha": sha,
        "tree": {"sha": "a" * 40},
        "parents": [],
        "author": identity,
        "committer": identity,
        "message": "Initial commit",
    }


@pytest.mark.parametrize("offset", ["+0530", "-0330", "+0000", "-0000"])
def test_reconstruction(offset: str) -> None:
    raw = (
        f"tree {'a' * 40}\n"
        f"author Developer <dev@example.com> 0 {offset}\n"
        "committer Developer <dev@example.com> 0 +0000\n\n"
        "Initial commit\n"
    ).encode()
    sha = hashlib.sha1(
        f"commit {len(raw)}\0".encode() + raw, usedforsecurity=False
    ).hexdigest()
    assert reconstruct_unsigned_commit(sha, payload(sha)) == raw


def test_rejects_corruption() -> None:
    sha = "b" * 40
    with pytest.raises(GitHubError, match="reconstruction unavailable"):
        reconstruct_unsigned_commit(sha, payload(sha))


def test_rejects_signed_commit() -> None:
    sha = "b" * 40
    data = payload(sha)
    data["verification"] = {"signature": "unsupported signature"}
    with pytest.raises(GitHubError, match="Signed commit"):
        reconstruct_unsigned_commit(sha, data)


def test_rejects_oversized_message() -> None:
    sha = "b" * 40
    data = payload(sha)
    data["message"] = "x" * 8193
    with pytest.raises(GitHubError, match="oversized"):
        reconstruct_unsigned_commit(sha, data)


def test_rejects_mismatched_identity() -> None:
    with pytest.raises(GitHubError, match="identity mismatch"):
        reconstruct_unsigned_commit("a" * 40, payload("b" * 40))
