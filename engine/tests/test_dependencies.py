"""Tests for structural and textual dependency discovery."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mergemultiverse.dependencies import discover_structural_dependencies
from mergemultiverse.history import HistoryError


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    return repo


def _commit_file(repo: Path, rel: str, content: str, msg: str) -> str:
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(repo, "add", rel)
    _git(repo, "commit", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


def test_discovers_structural_and_textual_dependencies(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    base = _commit_file(repo, "shared.txt", "line1\n", "base")
    commit_a = _commit_file(repo, "shared.txt", "line1\nline2\n", "add line2")
    commit_b = _commit_file(repo, "shared.txt", "line1\nline2\nline3\n", "add line3")

    report = discover_structural_dependencies(repo, base, [commit_a, commit_b])
    structural = [e for e in report.edges if e.edge_type == "STRUCTURAL"]
    textual = [e for e in report.edges if e.edge_type == "TEXTUAL"]

    assert len(structural) == 1
    assert structural[0].epistemic_status == "STATIC_INFERENCE"
    assert "shared_path:shared.txt" in structural[0].evidence

    assert len(textual) == 1
    assert textual[0].epistemic_status == "DETERMINISTIC_FINDING"
    assert textual[0].source == commit_b
    assert textual[0].target == commit_a


def test_enforces_max_pairs_budget(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    base = _commit_file(repo, "a.txt", "1\n", "base")
    c1 = _commit_file(repo, "a.txt", "2\n", "c1")
    c2 = _commit_file(repo, "b.txt", "1\n", "c2")
    c3 = _commit_file(repo, "c.txt", "1\n", "c3")

    with pytest.raises(HistoryError, match="max_pairs"):
        discover_structural_dependencies(repo, base, [c1, c2, c3], max_pairs=2)
