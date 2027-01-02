# Experiment Validity Notes

- `comparison.py` rejects direct equivalence claims when test-suite digests differ (`NOT_COMPARABLE_SUITE_MISMATCH`).
- Infrastructure failures (timeouts, exit 137, missing modules, container runtime errors) are strictly separated from software build/test conflicts.
- `classify_stability` requires `min_repetitions` (default 3) before classifying `STABLE_OBSERVED_PASS` or `STABLE_OBSERVED_FAILURE`.
- Observed equivalence is explicitly scoped to the pinned test suite and protocol; finite tests never prove universal semantic equivalence.
