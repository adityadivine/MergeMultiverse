# Search

Count the space before execution. Generate lazily under explicit limits for universes, Git operations, experiments, wall time, storage and concurrency. Exhaustive enumeration may only be labeled exhaustive if all eligible candidates were examined. Constraint-aware enumeration must detect cycles and distinguish user, structural, observed and heuristic constraints. Heuristics may prioritize, but must not silently prune an exhaustive claim. Seeded sampling records seed, algorithm and selected candidates. Pairwise and higher-order results only support their tested context. Cancellation and unresolved outcomes must be visible.

## M04 candidate-generation preview

This preview generates orderings only; it does not build universes or run Git or
experiments. It supports 1–12 distinct commits, at most 1,000 returned candidates,
and a 0.01–30 second budget. Constraints use one-based operation indexes and
record user, structural or observed provenance; heuristic constraints are
rejected rather than used to prune an exhaustive search. Cycles are rejected.
The exact constraint-qualified count is computed by subset dynamic programming;
the unconstrained factorial is also reported. Timeouts and cancellation can
interrupt counting, in which case the eligible count is unknown.

Exhaustive and pairwise search enumerate lexicographic topological orderings;
coverage is exhaustive only if all constraint-qualified candidates were returned.
Sampled search uses SHA-256 of the explicit 64-bit seed to derive an affine
permutation over factorial ranks, unranked by the factoradic algorithm. This is
deterministic and avoids duplicate ranks but is not a claim of uniform random
sampling over constrained orders. It scans at most `max(1000, 20 * candidate
budget)` ranks, capped by the unconstrained space. The result records the
algorithm, seed, examined count, constraints, candidates and stop reason;
sampled coverage is never labeled exhaustive even when every candidate is found.
Each candidate also has a canonical universe-plan ID derived from the original
base, repository, reference and reordered operations; explicit mainlines follow
their commits. The original plan remains necessary to construct the full plan.
CLI results use version 1 and include the requested candidate and time budgets.
The seed is a decimal string in JSON to preserve all 64 bits in web consumers.
Wall-time cancellation can yield fewer candidates across different machines.
No heuristic prioritization, arbitrary repeated changes, concurrent execution,
Git-operation budget, persistent resume or storage budget is implemented.
