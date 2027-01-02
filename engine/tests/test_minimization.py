"""Tests for M10 delta-debugging failure minimization."""

from __future__ import annotations

from mergemultiverse.minimization import minimize_failure_sequence


def test_minimizes_to_one_minimal_subset() -> None:
    def oracle(seq: tuple[str, ...]) -> tuple[str, str | None]:
        if "B" in seq and "D" in seq:
            return ("failed", "fp-bd")
        return ("passed", None)

    report = minimize_failure_sequence(["A", "B", "C", "D", "E"], "fp-bd", oracle)
    assert report.minimal_sequence == ("B", "D")
    assert report.classification == "ONE_MINIMAL"
    assert report.budget_exhausted is False


def test_distinguishes_different_failure_and_infra_error() -> None:
    def oracle(seq: tuple[str, ...]) -> tuple[str, str | None]:
        if seq == ("A", "B", "C"):
            return ("failed", "fp-target")
        if seq == ("A", "B"):
            return ("failed", "fp-other")
        return ("infrastructure_failure", None)

    report = minimize_failure_sequence(["A", "B", "C"], "fp-target", oracle)
    assert report.minimal_sequence == ("A", "B", "C")
    assert report.classification == "ONE_MINIMAL"
    assert any(s.outcome == "different_failure" for s in report.steps)
    assert any(s.outcome == "infrastructure_failure" for s in report.steps)
