# Performance Report

Measured with `scripts/run_benchmarks.py` inside the isolated `python:3.13-bookworm` container (`--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, user `65534:65534`, 1 CPU, 512 MiB memory, 64 PIDs):

| Workload | Result | Notes |
| --- | --- | --- |
| Pairwise commutativity (`analyze_pairwise_commutativity`) | **87.60 ms** | Real 2-branch synthetic Git repo (`BOTH_IDENTICAL_TREES`) |
| Delta-debugging minimization (`minimize_failure_sequence`) | **0.07 ms** | 8 changes → minimal pair `("C", "F")`, 13 evaluations |
| FTS5 evidence search with historical cutoff | **0.66 ms** | 100 indexed chunks, top 10 hits |

Single-run synthetic micro-benchmarks only; large-repository and multi-container concurrency benchmarks remain future work.
