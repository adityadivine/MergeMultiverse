"""Tests for M11 counterfactual omission vs revert and abandoned branch transplant."""

from __future__ import annotations

import subprocess
from pathlib import Path

from mergemultiverse.counterfactual import (
    compare_omission_and_revert,
    transplant_abandoned_branch,
)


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
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    return repo


def _commit(repo: Path, rel: str, content: str, msg: str) -> str:
    (repo / rel).write_text(content, encoding="utf-8")
    _git(repo, "add", rel)
    _git(repo, "commit", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


def test_omission_and_abandoned_branch_transplant(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    base = _commit(repo, "base.txt", "0\n", "base")
    c_a = _commit(repo, "a.txt", "a\n", "a")
    c_b = _commit(repo, "b.txt", "b\n", "b")

    cmp_res = compare_omission_and_revert(repo, base, (c_a, c_b), c_a)
    assert cmp_res.omission_result.status == "constructed"
    assert cmp_res.revert_result.status == "constructed"
    assert cmp_res.trees_match is False

    _git(repo, "checkout", "-b", "abandoned", base)
    c_ab = _commit(repo, "exp.txt", "exp\n", "abandoned")
    transplanted = transplant_abandoned_branch(repo, c_b, (c_ab,))
    assert transplanted.status == "constructed"
    assert transplanted.tree is not None
