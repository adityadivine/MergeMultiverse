# Performance Report

Measured inside the isolated `python:3.13-bookworm` container (`--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, user `65534:65534`, 1 CPU, 512 MiB memory, 64 PIDs):

## Micro-benchmarks (`scripts/run_benchmarks.py`)
| Workload | Result | Notes |
| --- | --- | --- |
| Pairwise commutativity (`analyze_pairwise_commutativity`) | **87.60 ms** | Real 2-branch synthetic Git repo (`BOTH_IDENTICAL_TREES`) |
| Delta-debugging minimization (`minimize_failure_sequence`) | **0.07 ms** | 8 changes → minimal pair `("C", "F")`, 13 evaluations |
| FTS5 evidence search with historical cutoff | **0.66 ms** | 100 indexed chunks, top 10 hits |

## Larger 50-commit repo benchmark (`scripts/verify_release_checks.py`)
| Workload | Result | Notes |
| --- | --- | --- |
| `inspect_history` (50 commits) | **47.90 ms** | Private descriptor-based snapshot + strict `fsck` |
| `analyze_pairwise_commutativity` (50-commit repo) | **144.83 ms** | `BOTH_IDENTICAL_TREES` |
| `discover_structural_dependencies` (5 changes / 10 pairs) | **1621.09 ms** | Real Git replays + `describe_change` |
| `EvidenceIndex` FTS5 indexing (500 chunks) | **268.66 ms** | With secret redaction |
| `EvidenceIndex` FTS5 search with cutoff (500 chunks, top 10) | **1.51 ms** | Historical cutoff enforced |

Single-run synthetic benchmarks on one container configuration; multi-container concurrency benchmarks remain future work.
