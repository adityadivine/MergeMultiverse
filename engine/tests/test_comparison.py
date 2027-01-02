"""Tests for M08 behavioural comparison, fingerprinting, and flakiness."""

from __future__ import annotations

from mergemultiverse.comparison import (
    ObservationRecord,
    classify_stability,
    compare_observations,
    normalize_failure_fingerprint,
)


def test_fingerprint_strips_volatile_noise() -> None:
    fp1 = normalize_failure_fingerprint(
        stage="test",
        exit_code=1,
        stderr="\x1b[31mError at 2027-01-02T12:00:00Z addr 0x7fff123456\n1 failed in 1.23s",
    )
    fp2 = normalize_failure_fingerprint(
        stage="test",
        exit_code=1,
        stderr="Error at 2027-01-03T09:15:22Z addr 0xdeadbeef00\n1 failed in 4.56s",
    )
    assert fp1 == fp2


def test_compare_rejects_suite_mismatch_and_infra_failure() -> None:
    ref = ObservationRecord("u1", "a" * 40, "passed", 0, "suite-1", tests_passed=10)
    diff_suite = ObservationRecord("u2", "b" * 40, "passed", 0, "suite-2", tests_passed=10)
    r1 = compare_observations(ref, diff_suite)
    assert r1.outcome_classification == "NOT_COMPARABLE_SUITE_MISMATCH"
    assert r1.epistemic_status == "INCONCLUSIVE"

    infra = ObservationRecord("u3", "b" * 40, "infrastructure_failure", None, "suite-1")
    r2 = compare_observations(ref, infra)
    assert r2.outcome_classification == "INFRASTRUCTURE_FAILURE"

    eq = compare_observations(ref, ObservationRecord("u4", "b" * 40, "passed", 0, "suite-1", 10))
    assert eq.outcome_classification == "OBSERVED_EQUIVALENT_UNDER_PROTOCOL"
    assert eq.epistemic_status == "EXPERIMENTAL_FINDING"


def test_classify_stability() -> None:
    p = ObservationRecord("u1", None, "passed", 0, "s")
    f = ObservationRecord("u1", None, "test_conflict", 1, "s")
    i = ObservationRecord("u1", None, "infrastructure_failure", None, "s")
    assert classify_stability([p, p]) == "INSUFFICIENT_REPETITIONS"
    assert classify_stability([p, p, p]) == "STABLE_OBSERVED_PASS"
    assert classify_stability([f, f, f]) == "STABLE_OBSERVED_FAILURE"
    assert classify_stability([p, f, p]) == "MIXED_OUTCOMES"
    assert classify_stability([p, i, p]) == "INFRASTRUCTURE_INSTABILITY"
