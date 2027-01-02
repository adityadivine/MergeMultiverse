"""Tests for M12 SQLite persistence, CAS integrity, and export/import."""

from __future__ import annotations

from pathlib import Path

import pytest

from mergemultiverse.history import HistoryError
from mergemultiverse.storage import LocalStore


def test_cas_deduplication_and_integrity(tmp_path: Path) -> None:
    store = LocalStore(tmp_path / "store")
    d1 = store.put_artifact(b"hello world", created_at="2027-01-02T00:00:00Z")
    d2 = store.put_artifact(b"hello world", created_at="2027-01-02T00:00:01Z")
    assert d1 == d2
    assert store.get_artifact(d1) == b"hello world"

    # Tamper with artifact on disk
    art_path = store.cas_dir / d1[:2] / d1
    art_path.write_bytes(b"corrupted!!")
    with pytest.raises(HistoryError, match="integrity"):
        store.get_artifact(d1)


def test_investigation_export_and_import_roundtrip(tmp_path: Path) -> None:
    s1 = LocalStore(tmp_path / "s1")
    s1.save_investigation(
        investigation_id="inv-1",
        title="Test Investigation",
        repository_id="11111111-1111-1111-1111-111111111111",
        payload={"universes": ["u1", "u2"]},
        created_at="2027-01-02T00:00:00Z",
    )
    export_file = tmp_path / "inv-1.json"
    s1.export_investigation("inv-1", export_file)

    s2 = LocalStore(tmp_path / "s2")
    s2.import_investigation(export_file)
    loaded = s2.load_investigation("inv-1")
    assert loaded["title"] == "Test Investigation"
    assert loaded["payload"] == {"universes": ["u1", "u2"]}
