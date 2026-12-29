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
