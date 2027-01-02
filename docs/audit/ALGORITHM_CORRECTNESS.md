# Algorithm Correctness Notes

- **M03 Universe construction**: Private index/metadata copy; explicit merge parent/mainline required; dirty source worktrees untouched.
- **M04 Search**: Bounded exhaustive/pairwise/constraint-aware/seeded sampling; never labels sampled runs as exhaustive.
- **M05 Commutativity & dependencies**: Separates `STATIC_INFERENCE` (file overlap) from `DETERMINISTIC_FINDING` (observed textual conflict or tree divergence); explicitly scopes away universal semantic equivalence.
- **M09 Interactions**: Marks `minimality_verified=True` only when every proper subset of the combination was tested and passed.
- **M10 Minimization**: Distinguishes `ONE_MINIMAL` (all single-element removals checked), `LOCALLY_MINIMAL`, `BEST_OBSERVED_CANDIDATE` (budget exhausted), and `INCONCLUSIVE`. Preserves sequence order and matches normalized failure fingerprints.
