# Plan

## Vision and scope

An open-source, local-first laboratory for pinned alternative software histories, controlled observation and evidence-backed comparison. The initial survey in RESEARCH.md shows substantial overlap with speculative merging and patch theory; the proposed synthesis is not a claim of novelty. It is not a hosted CI, automatic merge service, semantic proof system or prediction of human decisions.

## Architecture and dependencies

A static React/TypeScript frontend supports clearly labelled synthetic examples and connects optionally to an authenticated loopback API. A deterministic Python engine handles repository inspection, canonical plans, isolated Git replay, search, persistence and evidence. Approved experiments run only in verified disposable containers. Local AI is optional, evidence-scoped and cannot bypass deterministic approval. Contracts version the boundary between runtimes. See docs/architecture and docs/security.

## Milestones and acceptance

Each milestone depends on its preceding deterministic foundations; AI (M16–M20) follows a reliable deterministic engine. Acceptance is a gate, not a schedule.

| ID | Scope | Acceptance evidence |
|---|---|---|
| M00 | Research, architecture, security, contracts | Sourced research, uncertainty, threat boundaries and explicit gates reviewed. |
| M01 | Monorepo, tooling, CI, contracts | Reproducible installs, lint, type checks, tests and production build pass. |
| M02 | Repository and history | Real Git, unchanged sources, explicit history limitations. |
| M03 | Changes and universes | Deterministic replay, conflicts and explicit merge semantics tested. |
| M04 | Search | Budgets, reproducibility and exhaustive/sampled distinction tested. |
| M05 | Commutativity and structural dependencies | Synthetic ordering cases; observations separated from heuristics. |
| M06 | Isolation and approvals | Actual container and adversarial isolation verification; no host fallback. |
| M07 | Build and test adapters | Actual synthetic builds/tests; infrastructure failure classification. |
| M08 | Behavioral comparison | Comparable protocols; bounded equivalence claims. |
| M09 | Hidden and higher-order interactions | Tested fixtures and evidence-backed findings. |
| M10 | Failure minimization | Fingerprints, non-monotonic cases and qualified minimality. |
| M11 | Omission, revert, transplantation | Distinct intervention semantics and reference limitations. |
| M12 | Persistence and reproducibility | Cross-runtime contracts, recovery and exports. |
| M13 | Loopback API and jobs | Streaming, cancellation, recovery and security tested. |
| M14 | Core workbench | Browser workflows; static and connected states explicit. |
| M15 | Advanced workbench and reports | Reachable workflows, reproducible reports, mobile/accessibility. |
| M16 | Optional local AI foundation | Deterministic engine independent; real integration where available. |
| M17 | Retrieval | Semantic and keyword retrieval, cutoff and persistence verified. |
| M18 | Grounded LangChain | Actual integration and fabricated citation rejection tested. |
| M19 | LangGraph investigations | Actual graph, restartable checkpoints, bounded tools and approvals. |
| M20 | AI workspace | User-facing streaming, citations and unavailable states verified. |
| M21 | Evaluation | Measured reproducible results; mocks identified. |
| M22 | Hardening | Full CI, critical security issues resolved; installation and licenses checked. |
| M23 | Independent audit | Full traceability and real integrations audited. |
| M24 | Remediation and release | Critical/high issues resolved, limitations and readiness assessed. |

## Risks and strategy

Malicious Git configuration, filters, hooks, resource exhaustion, container escape and API abuse require deterministic controls and security regression tests. Historical reconstruction and environments can be unavailable. Search grows factorially; budgets and coverage are mandatory. Test unit, contracts, actual Git fixtures, adversarial isolation, storage migration, API, browser and end-to-end workflows. CI must pin dependencies and actions and avoid model downloads. Static Pages deployment is separate from the local engine. Release requires the specification's end-to-end user workflow and independent audit; no placeholder completion claims.
