"""Delta-debugging failure minimization engine (M10)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .history import HistoryError


@dataclass(frozen=True)
class MinimizationStep:
    """One candidate evaluation recorded during minimization."""

    candidate: tuple[str, ...]
    outcome: str  # reproduced | different_failure | passed | infrastructure_failure
    fingerprint: str | None
    from_cache: bool


@dataclass(frozen=True)
class MinimizationReport:
    """Result of budget-aware, sequence-preserving delta debugging."""

    original_sequence: tuple[str, ...]
    target_fingerprint: str
    minimal_sequence: tuple[str, ...]
    classification: str
    evaluations: int
    budget_exhausted: bool
    steps: tuple[MinimizationStep, ...]

    def to_portable(self) -> dict[str, object]:
        return {
            "version": "1",
            "original_sequence": list(self.original_sequence),
            "target_fingerprint": self.target_fingerprint,
            "minimal_sequence": list(self.minimal_sequence),
            "classification": self.classification,
            "evaluations": self.evaluations,
            "budget_exhausted": self.budget_exhausted,
            "steps": [
                {
                    "candidate": list(s.candidate),
                    "outcome": s.outcome,
                    "fingerprint": s.fingerprint,
                    "from_cache": s.from_cache,
                }
                for s in self.steps
            ],
        }


def minimize_failure_sequence(
    failing_sequence: Sequence[str],
    target_fingerprint: str,
    oracle: Callable[[tuple[str, ...]], tuple[str, str | None]],
    *,
    max_evaluations: int = 100,
) -> MinimizationReport:
    """Reduce a failing sequence while preserving order and matching target_fingerprint.

    Never assumes monotonicity and distinguishes different_failure and
    infrastructure_failure from original failure reproduction.
    """
    current = tuple(failing_sequence)
    if not current:
        raise HistoryError("failing_sequence must be non-empty.")
    if max_evaluations < 1:
        raise HistoryError("max_evaluations must be at least 1.")

    cache: dict[tuple[str, ...], tuple[str, str | None]] = {}
    steps: list[MinimizationStep] = []
    evals = 0
    budget_exhausted = False

    def test_candidate(cand: tuple[str, ...]) -> str:
        nonlocal evals, budget_exhausted
        if cand in cache:
            status, fp = cache[cand]
            outcome = _classify_outcome(status, fp, target_fingerprint)
            steps.append(MinimizationStep(cand, outcome, fp, True))
            return outcome
        if evals >= max_evaluations:
            budget_exhausted = True
            return "budget_exhausted"
        status, fp = oracle(cand)
        cache[cand] = (status, fp)
        evals += 1
        outcome = _classify_outcome(status, fp, target_fingerprint)
        steps.append(MinimizationStep(cand, outcome, fp, False))
        return outcome

    # Verify original reproduces target fingerprint
    orig_outcome = test_candidate(current)
    if orig_outcome != "reproduced":
        return MinimizationReport(
            original_sequence=tuple(failing_sequence),
            target_fingerprint=target_fingerprint,
            minimal_sequence=current,
            classification="INCONCLUSIVE",
            evaluations=evals,
            budget_exhausted=budget_exhausted,
            steps=tuple(steps),
        )

    # ddmin-style chunk removal, followed by 1-minimal verification pass
    n = 2
    while len(current) >= 2 and not budget_exhausted:
        chunk_size = max(1, (len(current) + n - 1) // n)
        reduced = False
        for start in range(0, len(current), chunk_size):
            complement = current[:start] + current[start + chunk_size :]
            if not complement:
                continue
            outcome = test_candidate(complement)
            if outcome == "budget_exhausted":
                break
            if outcome == "reproduced":
                current = complement
                n = max(n - 1, 2)
                reduced = True
                break
        if budget_exhausted:
            break
        if not reduced:
            if n >= len(current):
                break
            n = min(len(current), n * 2)

    # Verify 1-minimality if budget permits
    all_single_removals_checked = True
    if not budget_exhausted and len(current) >= 2:
        for i in range(len(current)):
            cand = current[:i] + current[i + 1 :]
            outcome = test_candidate(cand)
            if outcome == "budget_exhausted":
                all_single_removals_checked = False
                break
            if outcome == "reproduced":
                all_single_removals_checked = False
                break

    if budget_exhausted:
        classification = "BEST_OBSERVED_CANDIDATE"
    elif all_single_removals_checked:
        classification = "ONE_MINIMAL"
    else:
        classification = "LOCALLY_MINIMAL"

    return MinimizationReport(
        original_sequence=tuple(failing_sequence),
        target_fingerprint=target_fingerprint,
        minimal_sequence=current,
        classification=classification,
        evaluations=evals,
        budget_exhausted=budget_exhausted,
        steps=tuple(steps),
    )


def _classify_outcome(status: str, fp: str | None, target_fp: str) -> str:
    if status == "infrastructure_failure":
        return "infrastructure_failure"
    if status == "passed":
        return "passed"
    if fp == target_fp:
        return "reproduced"
    return "different_failure"
