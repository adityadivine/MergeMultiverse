"""Secret-redacting evidence ingestion and hybrid FTS5 retrieval with cutoff (M17)."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

_SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-./+=]{8,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
)


def redact_secrets(text: str) -> str:
    """Redact common credential patterns before indexing evidence."""
    result = text
    for pat in _SECRET_PATTERNS:
        result = pat.sub("[REDACTED]", result)
    return result


@dataclass(frozen=True)
class EvidenceChunk:
    """Indexed evidence chunk with provenance and timestamp for historical cutoff."""

    evidence_id: str
    repository_id: str
    universe_id: str | None
    evidence_type: str
    timestamp: str  # ISO-8601 UTC sortable string
    content: str
    content_sha256: str


class EvidenceIndex:
    """Local SQLite FTS5 evidence index enforcing strict historical cutoff filtering."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    evidence_id TEXT PRIMARY KEY,
                    repository_id TEXT NOT NULL,
                    universe_id TEXT,
                    evidence_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    content TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    evidence_id UNINDEXED,
                    content
                );
                """
            )

    def add_chunk(
        self,
        *,
        evidence_id: str,
        repository_id: str,
        evidence_type: str,
        timestamp: str,
        content: str,
        universe_id: str | None = None,
    ) -> EvidenceChunk:
        redacted = redact_secrets(content)
        digest = hashlib.sha256(redacted.encode("utf-8")).hexdigest()
        with self._connect() as conn:
            conn.execute("DELETE FROM chunks_fts WHERE evidence_id = ?", (evidence_id,))
            conn.execute(
                """
                INSERT OR REPLACE INTO chunks
                (evidence_id, repository_id, universe_id, evidence_type, timestamp,
                 content, content_sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id, repository_id, universe_id,
                    evidence_type, timestamp, redacted, digest,
                ),
            )
            conn.execute(
                "INSERT INTO chunks_fts (evidence_id, content) VALUES (?, ?)",
                (evidence_id, redacted),
            )
        return EvidenceChunk(
            evidence_id=evidence_id,
            repository_id=repository_id,
            universe_id=universe_id,
            evidence_type=evidence_type,
            timestamp=timestamp,
            content=redacted,
            content_sha256=digest,
        )

    def search(
        self,
        query: str,
        *,
        repository_id: str | None = None,
        cutoff_timestamp: str | None = None,
        limit: int = 10,
    ) -> tuple[EvidenceChunk, ...]:
        """Keyword search using FTS5 with strict historical cutoff (timestamp <= cutoff)."""
        tokens = [t for t in re.findall(r"[A-Za-z0-9_]+", query) if len(t) >= 2]
        if not tokens:
            return ()
        fts_query = " OR ".join(f'"{t}"' for t in tokens[:12])
        sql = (
            "SELECT c.evidence_id, c.repository_id, c.universe_id, c.evidence_type, "
            "c.timestamp, c.content, c.content_sha256 "
            "FROM chunks_fts f JOIN chunks c ON f.evidence_id = c.evidence_id "
            "WHERE chunks_fts MATCH ?"
        )
        params: list[object] = [fts_query]
        if repository_id is not None:
            sql += " AND c.repository_id = ?"
            params.append(repository_id)
        if cutoff_timestamp is not None:
            sql += " AND c.timestamp <= ?"
            params.append(cutoff_timestamp)
        sql += " ORDER BY bm25(chunks_fts) LIMIT ?"
        params.append(max(1, min(limit, 100)))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return tuple(
            EvidenceChunk(
                evidence_id=r[0],
                repository_id=r[1],
                universe_id=r[2],
                evidence_type=r[3],
                timestamp=r[4],
                content=r[5],
                content_sha256=r[6],
            )
            for r in rows
        )
