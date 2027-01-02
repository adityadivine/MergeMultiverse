# Requirements Traceability Matrix

| Milestone | Module / Deliverable | Classification |
| --- | --- | --- |
| M00 | `RESEARCH.md`, `PLAN.md`, `docs/architecture/*`, `docs/security/*` | `VERIFIED_COMPLETE` |
| M01 | Monorepo, lockfiles, CI (`engine`, `planning`, `web`), schemas | `VERIFIED_COMPLETE` |
| M02 | `history.py`, `change.py`, `github.py`, `acquisition.py` | `PARTIALLY_IMPLEMENTED` (Linux snapshot verified; live GitHub API & Windows snapshot open) |
| M03 | `universe.py`, `unsigned_commit.py` | `VERIFIED_COMPLETE` |
| M04 | `search.py` | `VERIFIED_COMPLETE` |
| M05 | `commutativity.py`, `dependencies.py` | `VERIFIED_COMPLETE` |
| M06 | `experiment.py` | `PARTIALLY_IMPLEMENTED` (approval/hardening verified; real untrusted container run needs approval) |
| M07 | `adapters.py` | `PARTIALLY_IMPLEMENTED` (detection/parsing/classification verified; live build/test runs open) |
| M08 | `comparison.py` | `VERIFIED_COMPLETE` |
| M09 | `interactions.py` | `VERIFIED_COMPLETE` |
| M10 | `minimization.py` | `VERIFIED_COMPLETE` |
| M11 | `counterfactual.py` | `VERIFIED_COMPLETE` |
| M12 | `storage.py` | `VERIFIED_COMPLETE` |
| M13 | `api.py` (security guards, jobs, SSE) | `PARTIALLY_IMPLEMENTED` (core primitives verified; live HTTP server binding open) |
| M14 | `apps/web/src/App.tsx` (Static Mode workbench) | `PARTIALLY_IMPLEMENTED` (Static Mode complete; Connected Mode API wiring open) |
| M15 | `reports.py`, Multiverse/Commutativity/Dependencies/Evidence tabs | `PARTIALLY_IMPLEMENTED` (safe exporters & tabs complete; full PDF/connected workflows open) |
| M16 | `ai/ollama.py` | `ENVIRONMENT_BLOCKED` (loopback validation tested; no local Ollama model) |
| M17 | `ai/retrieval.py` (FTS5 + redaction + cutoff) | `PARTIALLY_IMPLEMENTED` (FTS5 & cutoff verified; FAISS/embeddings optional/deferred) |
| M18 | `ai/grounding.py` | `PARTIALLY_IMPLEMENTED` (citation & classification validator verified; live LangChain chain open) |
| M19 | `ai/workflow.py` | `PARTIALLY_IMPLEMENTED` (checkpointed state machine & human gate verified; live LangGraph open) |
| M20 | `Local AI` tab in `apps/web/src/App.tsx` | `PARTIALLY_IMPLEMENTED` (honest unavailable state & setup docs; live streaming UI open) |
| M21 | Evaluation & benchmarks | `INTENTIONALLY_DEFERRED` (no fabricated numbers) |
| M22 | Hardening, licensing review (MPL-2.0 `pathspec`) | `PARTIALLY_IMPLEMENTED` |
| M23 | `docs/audit/*` | `VERIFIED_COMPLETE` |
| M24 | `REMEDIATION_PLAN.md`, `RELEASE_READINESS.md` | `VERIFIED_COMPLETE` |
