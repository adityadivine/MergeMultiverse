"""Validate live GitHub API responses and run larger 50-commit repo benchmark."""

from __future__ import annotations

import base64
import json
import subprocess
import tempfile
import time
from pathlib import Path

from mergemultiverse.ai.retrieval import EvidenceIndex
from mergemultiverse.commutativity import analyze_pairwise_commutativity
from mergemultiverse.dependencies import discover_structural_dependencies
from mergemultiverse.github import _decode_history, _decode_response
from mergemultiverse.history import inspect_history


def main() -> None:
    # 1. Live GitHub API compatibility check
    repo_json = Path("/data/.tmp_gh_repo.json").read_bytes()
    if repo_json.startswith(b"\xef\xbb\xbf"):
        repo_json = repo_json[3:]
    repo_env = json.dumps(
        {"body": base64.b64encode(repo_json).decode("ascii"), "has_next": False}
    ).encode("utf-8")
    repo_parsed = _decode_response("adityadivine", "MergeMultiverse", repo_env)
    print(f"GH_REPO_OK={repo_parsed.owner}/{repo_parsed.name} default={repo_parsed.default_branch}")

    commits_raw = Path("/data/.tmp_gh_commits.json").read_bytes()
    if commits_raw.startswith(b"\xef\xbb\xbf"):
        commits_raw = commits_raw[3:]
    commits = json.loads(commits_raw.decode("utf-8"))
    head_sha = commits[0]["sha"]
    hist_env = json.dumps(
        {"body": base64.b64encode(commits_raw).decode("ascii"), "has_next": True}
    ).encode("utf-8")
    hist_parsed = _decode_history(
        "adityadivine", "MergeMultiverse", head_sha, 1, 5, hist_env
    )
    print(f"GH_COMMITS_OK=count={len(hist_parsed.commits)} head={head_sha[:12]}")

    # 2. Larger 50-commit synthetic repository benchmark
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
        (repo / "init.txt").write_text("0\n", encoding="utf-8")
        git("add", "init.txt")
        git("commit", "-m", "init")
        base = git("rev-parse", "HEAD")

        commits_list = []
        for i in range(50):
            (repo / f"f{i % 10}.txt").write_text(f"v{i}\n", encoding="utf-8")
            git("add", f"f{i % 10}.txt")
            git("commit", "-m", f"commit {i}")
            commits_list.append(git("rev-parse", "HEAD"))

        t0 = time.perf_counter()
        hist = inspect_history(repo, limit=50)
        t1 = time.perf_counter()
        print(f"HIST_50_MS={(t1 - t0) * 1000:.2f} COUNT={len(hist.commits)}")

        t2 = time.perf_counter()
        comm = analyze_pairwise_commutativity(repo, base, commits_list[0], commits_list[1])
        t3 = time.perf_counter()
        print(f"COMM_50_MS={(t3 - t2) * 1000:.2f} FINDING={comm.finding}")

        t4 = time.perf_counter()
        deps = discover_structural_dependencies(repo, base, commits_list[:5])
        t5 = time.perf_counter()
        print(f"DEPS_5_MS={(t5 - t4) * 1000:.2f} EDGES={len(deps.edges)}")

        idx = EvidenceIndex(root / "idx.sqlite3")
        t6 = time.perf_counter()
        for i in range(500):
            idx.add_chunk(
                evidence_id=f"ev-{i}",
                repository_id="r1",
                evidence_type="commit",
                timestamp="2026-01-01T00:00:00Z",
                content=f"commit {i} parser config change module_{i % 20}",
            )
        t7 = time.perf_counter()
        hits = idx.search(
            "parser config module_5",
            repository_id="r1",
            cutoff_timestamp="2026-12-31T00:00:00Z",
            limit=10,
        )
        t8 = time.perf_counter()
        print(f"FTS5_INDEX_500_MS={(t7 - t6) * 1000:.2f}")
        print(f"FTS5_SEARCH_500_MS={(t8 - t7) * 1000:.2f} HITS={len(hits)}")


if __name__ == "__main__":
    main()
