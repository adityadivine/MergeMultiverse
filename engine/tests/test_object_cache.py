from pathlib import Path

import pytest

from mergemultiverse.object_cache import CacheError, ObjectCache, object_id


def test_cache_survives_reopening(tmp_path: Path) -> None:
    path = tmp_path / "objects.sqlite3"
    data = b"persistent object"
    oid = object_id("blob", data)
    with ObjectCache(path) as cache:
        cache.put("blob", oid, data)
    with ObjectCache(path) as cache:
        assert cache.get("blob", oid) == data


def test_missing_object(tmp_path: Path) -> None:
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        assert cache.get("blob", "a" * 40) is None


def test_rejects_hash_mismatch(tmp_path: Path) -> None:
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        with pytest.raises(CacheError, match="identity mismatch"):
            cache.put("blob", "a" * 40, b"incorrect data")


def test_detects_corrupted_cached_object(tmp_path: Path) -> None:
    data = b"original"
    oid = object_id("blob", data)
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        cache.put("blob", oid, data)
        cache.connection.execute(
            "UPDATE objects SET data = ? WHERE oid = ?", (b"modified", oid)
        )
        cache.connection.commit()
        assert cache.get("blob", oid) is None
        assert cache.stats()["entries"] == 0


def test_entry_budget(tmp_path: Path) -> None:
    with ObjectCache(tmp_path / "objects.sqlite3", max_entries=2) as cache:
        for data in (b"first", b"second", b"third"):
            cache.put("blob", object_id("blob", data), data)
        assert cache.stats()["entries"] == 2
        assert cache.get("blob", object_id("blob", b"first")) is None


def test_recently_accessed_object_survives(tmp_path: Path) -> None:
    first = object_id("blob", b"first")
    second = object_id("blob", b"second")
    third = object_id("blob", b"third")
    with ObjectCache(tmp_path / "objects.sqlite3", max_entries=2) as cache:
        cache.put("blob", first, b"first")
        cache.put("blob", second, b"second")
        assert cache.get("blob", first) == b"first"
        cache.put("blob", third, b"third")
        assert cache.get("blob", second) is None
        assert cache.get("blob", first) == b"first"


def test_byte_budget(tmp_path: Path) -> None:
    with ObjectCache(tmp_path / "objects.sqlite3", max_bytes=1024 * 1024) as cache:
        first = b"a" * (768 * 1024)
        second = b"b" * (768 * 1024)
        cache.put("blob", object_id("blob", first), first)
        cache.put("blob", object_id("blob", second), second)
        assert cache.stats()["entries"] == 1
        assert cache.stats()["object_bytes"] <= 1024 * 1024


def test_clear_cache(tmp_path: Path) -> None:
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        data = b"temporary"
        cache.put("blob", object_id("blob", data), data)
        cache.clear()
        assert cache.stats()["entries"] == 0
        assert cache.stats()["object_bytes"] == 0


def test_oversized_object_rejected() -> None:
    with pytest.raises(CacheError, match="size limit"):
        object_id("blob", b"x" * (1024 * 1024 + 1))


def test_invalid_oid_rejected(tmp_path: Path) -> None:
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        with pytest.raises(CacheError, match="Invalid Git object identity"):
            cache.get("blob", "../invalid")


def test_symbolic_link_rejected(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.touch()
    link = tmp_path / "cache.sqlite3"
    link.symlink_to(target)
    with pytest.raises(CacheError, match="Symbolic link"):
        ObjectCache(link)
