"""Reproducible micro-benchmark for MergeMultiverse deterministic engine."""

from __future__ import annotations

import subprocess
import tempfile
import time
from pathlib import Path

from mergemultiverse.ai.retrieval import EvidenceIndex
from mergemultiverse.commutativity import analyze_pairwise_commutativity
from mergemultiverse.minimization import minimize_failure_sequence


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        repo = root / "repo"
        repo.mkdir()

        def git(*args: str) -> str:
            return subprocess.run(
                ["git", "-C", str(repo), *args],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()

        git("init", "-b", "main")
        git("config", "user.name", "Bench")
        git("config", "user.email", "bench@example.com")
        (repo / "base.txt").write_text("0\n", encoding="utf-8")
        git("add", "base.txt")
        git("commit", "-m", "base")
        base = git("rev-parse", "HEAD")

        git("checkout", "-b", "a", base)
        (repo / "a.txt").write_text("a\n", encoding="utf-8")
        git("add", "a.txt")
        git("commit", "-m", "a")
        ca = git("rev-parse", "HEAD")

        git("checkout", "-b", "b", base)
        (repo / "b.txt").write_text("b\n", encoding="utf-8")
        git("add", "b.txt")
        git("commit", "-m", "b")
        cb = git("rev-parse", "HEAD")

        t0 = time.perf_counter()
        finding = analyze_pairwise_commutativity(repo, base, ca, cb)
        t1 = time.perf_counter()
        assert finding.finding == "BOTH_IDENTICAL_TREES"

        t2 = time.perf_counter()
        rep = minimize_failure_sequence(
            list("ABCDEFGH"),
            "fp",
            lambda s: ("failed", "fp") if "C" in s and "F" in s else ("passed", None),
        )
        t3 = time.perf_counter()
        assert rep.minimal_sequence == ("C", "F")

        idx = EvidenceIndex(root / "idx.sqlite3")
        for i in range(100):
            idx.add_chunk(
                evidence_id=f"ev-{i}",
                repository_id="r1",
                evidence_type="commit",
                timestamp="2026-01-01T00:00:00Z",
                content=f"commit {i} parser config change",
            )
        t4 = time.perf_counter()
        hits = idx.search(
            "parser config",
            repository_id="r1",
            cutoff_timestamp="2026-12-31T00:00:00Z",
            limit=10,
        )
        t5 = time.perf_counter()
        assert len(hits) == 10

        print(f"COMMUTATIVITY_MS={(t1 - t0) * 1000:.2f}")
        print(f"MINIMIZATION_MS={(t3 - t2) * 1000:.2f} EVALS={rep.evaluations}")
        print(f"FTS5_SEARCH_MS={(t5 - t4) * 1000:.2f} HITS={len(hits)}")


if __name__ == "__main__":
    main()
