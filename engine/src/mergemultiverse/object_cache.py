"""Persistent bounded cache for verified Git objects."""
from __future__ import annotations

import hashlib
import re
import sqlite3
import stat
import time
from pathlib import Path
from typing import Literal

ObjectKind = Literal["blob", "tree", "commit"]
MAX_OBJECT_BYTES = 1024 * 1024
DEFAULT_CACHE_BYTES = 64 * 1024 * 1024
DEFAULT_CACHE_ENTRIES = 4096


class CacheError(Exception):
    """Safe diagnostic for cache failures."""


def object_id(kind: ObjectKind, data: bytes) -> str:
    if kind not in {"blob", "tree", "commit"}:
        raise CacheError("Unsupported Git object type.")
    if len(data) > MAX_OBJECT_BYTES:
        raise CacheError("Git object exceeds cache size limit.")
    header = f"{kind} {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data, usedforsecurity=False).hexdigest()


def validate_oid(oid: str) -> None:
    if not re.fullmatch(r"[a-f0-9]{40}", oid):
        raise CacheError("Invalid Git object identity.")


class ObjectCache:
    """Explicitly opened cache in a trusted local directory."""

    def __init__(
        self, path: Path, *, max_bytes: int = DEFAULT_CACHE_BYTES,
        max_entries: int = DEFAULT_CACHE_ENTRIES,
    ) -> None:
        if not MAX_OBJECT_BYTES <= max_bytes <= 512 * 1024 * 1024:
            raise CacheError("Invalid cache byte budget.")
        if not 1 <= max_entries <= 16384:
            raise CacheError("Invalid cache entry budget.")
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        if path.is_symlink():
            raise CacheError("Symbolic link cache paths are unsupported.")
        if path.exists() and not stat.S_ISREG(path.stat().st_mode):
            raise CacheError("Cache path must be a regular file.")
        for suffix in ("-journal", "-wal", "-shm"):
            sidecar = Path(str(path) + suffix)
            if sidecar.is_symlink() or (
                sidecar.exists() and not stat.S_ISREG(sidecar.stat().st_mode)
            ):
                raise CacheError("Unsafe SQLite sidecar path.")
        try:
            self.connection = sqlite3.connect(path, timeout=5)
            self.connection.execute("PRAGMA busy_timeout = 5000")
            self.connection.execute("PRAGMA trusted_schema = OFF")
            self.connection.execute("PRAGMA journal_mode = DELETE")
            page_size = int(self.connection.execute("PRAGMA page_size").fetchone()[0])
            page_limit = (max_bytes * 2 + 4 * 1024 * 1024) // page_size
            if self.connection.execute("PRAGMA page_count").fetchone()[0] > page_limit:
                self.connection.close()
                raise CacheError("Existing database exceeds physical page budget.")
            self.connection.execute(f"PRAGMA max_page_count = {page_limit}")
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS objects (
                    kind TEXT NOT NULL, oid TEXT NOT NULL,
                    data BLOB NOT NULL, size INTEGER NOT NULL,
                    accessed INTEGER NOT NULL,
                    PRIMARY KEY (kind, oid)
                )
            """)
            self.connection.commit()
        except sqlite3.Error as exc:
            raise CacheError("Unable to initialize object cache.") from exc

    def put(self, kind: ObjectKind, oid: str, data: bytes) -> None:
        validate_oid(oid)
        if object_id(kind, data) != oid:
            raise CacheError("Git object identity mismatch.")
        try:
            with self.connection:
                self.connection.execute("""
                    INSERT INTO objects (kind, oid, data, size, accessed)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(kind, oid) DO UPDATE SET
                        data = excluded.data, size = excluded.size,
                        accessed = excluded.accessed
                """, (kind, oid, data, len(data), time.time_ns()))
                self._evict()
        except sqlite3.Error as exc:
            raise CacheError("Unable to store Git object.") from exc

    def get(self, kind: ObjectKind, oid: str) -> bytes | None:
        validate_oid(oid)
        try:
            with self.connection:
                self.connection.execute("BEGIN IMMEDIATE")
                row = self.connection.execute("""
                    SELECT size, length(data),
                        CASE WHEN length(data) <= ? THEN data ELSE NULL END
                    FROM objects WHERE kind = ? AND oid = ?
                """, (MAX_OBJECT_BYTES, kind, oid)).fetchone()
                if row is None:
                    return None
                size, actual_size, data = row
                if not (isinstance(data, bytes) and size == actual_size
                        and object_id(kind, data) == oid):
                    self.connection.execute(
                        "DELETE FROM objects WHERE kind = ? AND oid = ?", (kind, oid)
                    )
                    return None
                self.connection.execute(
                    "UPDATE objects SET accessed = ? WHERE kind = ? AND oid = ?",
                    (time.time_ns(), kind, oid),
                )
                return data
        except sqlite3.Error as exc:
            raise CacheError("Unable to retrieve Git object.") from exc

    def _evict(self) -> None:
        count, total = self.connection.execute(
            "SELECT COUNT(*), COALESCE(SUM(length(data)), 0) FROM objects"
        ).fetchone()
        while count > self.max_entries or total > self.max_bytes:
            row = self.connection.execute("""
                SELECT kind, oid, length(data) FROM objects
                ORDER BY accessed ASC, kind ASC, oid ASC LIMIT 1
            """).fetchone()
            if row is None:
                break
            kind, oid, size = row
            self.connection.execute(
                "DELETE FROM objects WHERE kind = ? AND oid = ?", (kind, oid)
            )
            count -= 1
            total -= size

    def clear(self) -> None:
        try:
            with self.connection:
                self.connection.execute("DELETE FROM objects")
        except sqlite3.Error as exc:
            raise CacheError("Unable to clear object cache.") from exc

    def stats(self) -> dict[str, int]:
        count, total = self.connection.execute(
            "SELECT COUNT(*), COALESCE(SUM(length(data)), 0) FROM objects"
        ).fetchone()
        return {"entries": int(count), "object_bytes": int(total),
                "max_entries": self.max_entries, "max_bytes": self.max_bytes}

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> ObjectCache:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
