"""Tests for pairwise change commutativity analysis."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mergemultiverse.commutativity import analyze_pairwise_commutativity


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


@pytest.mark.skipif(
    subprocess.run(["git", "--version"], capture_output=True).returncode != 0,
    reason="git required",
)
def test_independent_changes_are_tree_commutative(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    base = _commit_file(repo, "base.txt", "base\n", "base")
    _git(repo, "checkout", "-b", "branch-a", base)
    commit_a = _commit_file(repo, "a.txt", "alpha\n", "add a")
    _git(repo, "checkout", "-b", "branch-b", base)
    commit_b = _commit_file(repo, "b.txt", "beta\n", "add b")

    finding = analyze_pairwise_commutativity(repo, base, commit_a, commit_b)
    assert finding.finding == "BOTH_IDENTICAL_TREES"
    assert finding.textual_commutative is True
    assert finding.tree_commutative is True
    assert finding.epistemic_status == "DETERMINISTIC_FINDING"
    assert finding.tree_ab == finding.tree_ba
    assert "does not establish build, test, or behavioural equivalence" in finding.scope_note


@pytest.mark.skipif(
    subprocess.run(["git", "--version"], capture_output=True).returncode != 0,
    reason="git required",
)
def test_order_dependent_conflict_classified(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    base = _commit_file(repo, "shared.txt", "line1\n", "base")
    commit_a = _commit_file(repo, "shared.txt", "line1\nline2\n", "add line2")
    commit_b = _commit_file(repo, "shared.txt", "line1\nline2\nline3\n", "add line3")

    finding = analyze_pairwise_commutativity(repo, base, commit_a, commit_b)
    assert finding.finding == "ONE_ORDER_CONFLICT"
    assert finding.textual_commutative is False
    assert finding.tree_commutative is False
    assert finding.status_ab == "constructed"
    assert finding.status_ba == "conflict"
    assert "shared.txt" in finding.conflicts_ba
