"""Local SQLite persistence and content-addressed artifact storage (M12)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from .history import HistoryError

SCHEMA_VERSION = 1
_MAX_ARTIFACT_BYTES = 16 * 1024 * 1024  # 16 MiB per artifact


class LocalStore:
    """Transactional SQLite store with content-addressed artifact storage."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root_dir / "mergemultiverse.sqlite3"
        self.cas_dir = self.root_dir / "artifacts"
        self.cas_dir.mkdir(exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_meta (
                    version INTEGER PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS investigations (
                    investigation_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    repository_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS artifacts (
                    sha256 TEXT PRIMARY KEY,
                    size_bytes INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS experiment_cache (
                    cache_key TEXT PRIMARY KEY,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            cur = conn.execute("SELECT version FROM schema_meta LIMIT 1").fetchone()
            if cur is None:
                conn.execute("INSERT INTO schema_meta (version) VALUES (?)", (SCHEMA_VERSION,))
            elif cur[0] != SCHEMA_VERSION:
                raise HistoryError(f"Unsupported schema version: {cur[0]}.")

    def put_artifact(self, data: bytes, *, created_at: str) -> str:
        """Store bytes in content-addressed storage and return SHA-256 hex digest."""
        if len(data) > _MAX_ARTIFACT_BYTES:
            raise HistoryError("Artifact exceeds maximum allowed size.")
        digest = hashlib.sha256(data).hexdigest()
        target = self.cas_dir / digest[:2] / digest
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO artifacts (sha256, size_bytes, created_at) VALUES (?, ?, ?)",
                (digest, len(data), created_at),
            )
        return digest

    def get_artifact(self, digest: str) -> bytes:
        """Retrieve artifact by SHA-256 and verify integrity."""
        if len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest):
            raise HistoryError("Invalid artifact digest.")
        target = self.cas_dir / digest[:2] / digest
        if not target.is_file():
            raise HistoryError("Artifact not found.")
        data = target.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise HistoryError("Artifact integrity check failed.")
        return data

    def save_investigation(
        self,
        *,
        investigation_id: str,
        title: str,
        repository_id: str,
        payload: dict[str, object],
        created_at: str,
    ) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO investigations
                (investigation_id, title, repository_id, payload_json, payload_sha256, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (investigation_id, title, repository_id, canonical, digest, created_at),
            )
        return digest

    def load_investigation(self, investigation_id: str) -> dict[str, object]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT title, repository_id, payload_json, payload_sha256, created_at "
                "FROM investigations WHERE investigation_id = ?",
                (investigation_id,),
            ).fetchone()
        if row is None:
            raise HistoryError("Investigation not found.")
        title, repo_id, payload_json, digest, created_at = row
        actual = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        if actual != digest:
            raise HistoryError("Stored investigation integrity check failed.")
        return {
            "investigation_id": investigation_id,
            "title": title,
            "repository_id": repo_id,
            "payload": json.loads(payload_json),
            "payload_sha256": digest,
            "created_at": created_at,
        }

    def export_investigation(self, investigation_id: str, out_path: Path) -> str:
        record = self.load_investigation(investigation_id)
        data = json.dumps(record, sort_keys=True, indent=2).encode("utf-8")
        out_path.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def import_investigation(self, artifact_path: Path) -> str:
        raw = artifact_path.read_bytes()
        if len(raw) > _MAX_ARTIFACT_BYTES:
            raise HistoryError("Imported investigation exceeds size limit.")
        record = json.loads(raw.decode("utf-8"))
        if not isinstance(record, dict):
            raise HistoryError("Invalid investigation artifact.")
        payload = record["payload"]
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        actual = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if actual != record.get("payload_sha256"):
            raise HistoryError("Imported investigation digest mismatch.")
        return self.save_investigation(
            investigation_id=str(record["investigation_id"]),
            title=str(record["title"]),
            repository_id=str(record["repository_id"]),
            payload=payload,
            created_at=str(record["created_at"]),
        )
