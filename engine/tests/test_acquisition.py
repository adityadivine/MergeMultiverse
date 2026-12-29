from pathlib import Path

import pytest

from mergemultiverse import acquisition
from mergemultiverse.acquisition import VerifiedAcquisition
from mergemultiverse.object_cache import ObjectCache, object_id


def test_blob_cache_avoids_repeated_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = b"verified blob"
    oid = object_id("blob", data)
    calls: list[tuple[str, str, str]] = []

    def fetch(owner: str, repository: str, sha: str) -> bytes:
        calls.append((owner, repository, sha))
        return data

    monkeypatch.setattr(acquisition, "public_verified_blob", fetch)
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        client = VerifiedAcquisition("owner", "repo", cache)
        first = client.blob(oid)
        second = client.blob(oid)
        assert first.data == second.data == data
        assert not first.from_cache
        assert second.from_cache
        assert calls == [("owner", "repo", oid)]


def test_cache_reused_across_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "objects.sqlite3"
    data = b"persisted blob"
    oid = object_id("blob", data)
    with ObjectCache(path) as cache:
        cache.put("blob", oid, data)

    def unexpected_fetch(*args: object) -> bytes:
        raise AssertionError("Network fetch must not occur on cache hit")

    monkeypatch.setattr(acquisition, "public_verified_blob", unexpected_fetch)
    with ObjectCache(path) as cache:
        result = VerifiedAcquisition("owner", "repo", cache).blob(oid)
        assert result.data == data
        assert result.from_cache


def test_acquisition_without_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    data = b"uncached blob"
    oid = object_id("blob", data)

    def fetch(owner: str, repository: str, sha: str) -> bytes:
        assert (owner, repository, sha) == ("owner", "repo", oid)
        return data

    monkeypatch.setattr(acquisition, "public_verified_blob", fetch)
    result = VerifiedAcquisition("owner", "repo").blob(oid)
    assert result.data == data
    assert result.oid == oid
    assert result.kind == "blob"
    assert not result.from_cache


def test_commit_cache_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = (
        f"tree {'a' * 40}\n"
        "author Developer <dev@example.com> 0 +0000\n"
        "committer Developer <dev@example.com> 0 +0000\n\n"
        "Initial commit\n"
    ).encode()
    oid = object_id("commit", raw)
    calls: list[str] = []

    def fetch(owner: str, repository: str, sha: str) -> bytes:
        assert (owner, repository, sha) == ("owner", "repo", oid)
        calls.append(sha)
        return raw

    monkeypatch.setattr(acquisition, "public_verified_commit", fetch)
    path = tmp_path / "objects.sqlite3"
    with ObjectCache(path) as cache:
        first = VerifiedAcquisition("owner", "repo", cache).commit(oid)
        assert first.data == raw
        assert first.kind == "commit"
        assert not first.from_cache
    with ObjectCache(path) as cache:
        second = VerifiedAcquisition("owner", "repo", cache).commit(oid)
        assert second.data == raw
        assert second.from_cache
    assert calls == [oid]


def test_corrupted_commit_cache_refetches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = b"verified commit bytes"
    oid = object_id("commit", raw)

    def fetch(owner: str, repository: str, sha: str) -> bytes:
        assert (owner, repository, sha) == ("owner", "repo", oid)
        return raw

    monkeypatch.setattr(acquisition, "public_verified_commit", fetch)
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        cache.put("commit", oid, raw)
        cache.connection.execute(
            "UPDATE objects SET data = ? WHERE oid = ?", (b"corrupt", oid)
        )
        cache.connection.commit()
        result = VerifiedAcquisition("owner", "repo", cache).commit(oid)
        assert result.data == raw
        assert not result.from_cache
        assert cache.get("commit", oid) == raw
