"""Behavioural comparison, failure fingerprinting, and flakiness classification (M08)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_TIMESTAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?")
_DURATION_RE = re.compile(r"\bin\s+\d+(?:\.\d+)?s\b")
_MEM_ADDR_RE = re.compile(r"0x[0-9a-fA-F]{6,}")


def normalize_failure_fingerprint(
    *,
    stage: str,
    exit_code: int | None,
    stderr: str,
    stdout: str = "",
) -> str:
    """Compute a normalized SHA-256 failure fingerprint stripping volatile noise."""
    combined = f"{stage}\n{exit_code}\n{stderr}\n{stdout}"
    cleaned = _ANSI_RE.sub("", combined)
    cleaned = _TIMESTAMP_RE.sub("<TS>", cleaned)
    cleaned = _DURATION_RE.sub("in <DUR>s", cleaned)
    cleaned = _MEM_ADDR_RE.sub("<ADDR>", cleaned)
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    canonical = "\n".join(lines[-50:]).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True)
class ObservationRecord:
    """Single universe execution observation under a pinned test suite."""

    universe_id: str
    tree: str | None
    status: str  # passed | build_conflict | test_conflict | infrastructure_failure | conflict
    exit_code: int | None
    test_suite_digest: str
    tests_passed: int = 0
    tests_failed: int = 0
    tests_skipped: int = 0
    failure_fingerprint: str | None = None
    duration_ms: float | None = None


@dataclass(frozen=True)
class ComparisonReport:
    """Observed comparison between reference and alternative universe observations."""

    reference_universe_id: str
    alternative_universe_id: str
    tree_equivalent: bool | None
    suite_comparable: bool
    outcome_classification: str
    epistemic_status: str
    notes: tuple[str, ...]

    def to_portable(self) -> dict[str, object]:
        return {
            "version": "1",
            "reference_universe_id": self.reference_universe_id,
            "alternative_universe_id": self.alternative_universe_id,
            "tree_equivalent": self.tree_equivalent,
            "suite_comparable": self.suite_comparable,
            "outcome_classification": self.outcome_classification,
            "epistemic_status": self.epistemic_status,
            "notes": list(self.notes),
        }


def compare_observations(
    reference: ObservationRecord,
    alternative: ObservationRecord,
) -> ComparisonReport:
    """Compare two universe observations without overstating finite test equivalence."""
    notes: list[str] = []
    tree_eq: bool | None = None
    if reference.tree is not None and alternative.tree is not None:
        tree_eq = reference.tree == alternative.tree

    suite_comparable = reference.test_suite_digest == alternative.test_suite_digest
    if not suite_comparable:
        notes.append("Test suite digests differ; pass/fail counts are not directly comparable.")

    ref_total = reference.tests_passed + reference.tests_failed
    alt_total = alternative.tests_passed + alternative.tests_failed
    if suite_comparable and alt_total < ref_total:
        notes.append(
            "Alternative ran fewer tests than reference; removed tests invalidate equivalence."
        )

    if "infrastructure_failure" in {reference.status, alternative.status}:
        return ComparisonReport(
            reference_universe_id=reference.universe_id,
            alternative_universe_id=alternative.universe_id,
            tree_equivalent=tree_eq,
            suite_comparable=suite_comparable,
            outcome_classification="INFRASTRUCTURE_FAILURE",
            epistemic_status="INCONCLUSIVE",
            notes=tuple(notes) + (
                "Infrastructure failures cannot be compared as software behaviour.",
            ),
        )

    if not suite_comparable:
        return ComparisonReport(
            reference_universe_id=reference.universe_id,
            alternative_universe_id=alternative.universe_id,
            tree_equivalent=tree_eq,
            suite_comparable=False,
            outcome_classification="NOT_COMPARABLE_SUITE_MISMATCH",
            epistemic_status="INCONCLUSIVE",
            notes=tuple(notes),
        )

    if (
        reference.status == alternative.status
        and reference.failure_fingerprint == alternative.failure_fingerprint
        and ref_total == alt_total
    ):
        outcome = "OBSERVED_EQUIVALENT_UNDER_PROTOCOL"
        notes.append(
            "Observed equivalence applies only to the pinned test suite and protocol; "
            "it is not proof of universal semantic equivalence."
        )
    else:
        outcome = "OBSERVED_DIFFERENCE"

    return ComparisonReport(
        reference_universe_id=reference.universe_id,
        alternative_universe_id=alternative.universe_id,
        tree_equivalent=tree_eq,
        suite_comparable=True,
        outcome_classification=outcome,
        epistemic_status="EXPERIMENTAL_FINDING",
        notes=tuple(notes),
    )


def classify_stability(
    observations: Sequence[ObservationRecord],
    *,
    min_repetitions: int = 3,
) -> str:
    """Classify repeated execution results for flakiness detection."""
    if not observations:
        return "INSUFFICIENT_REPETITIONS"
    statuses = {obs.status for obs in observations}
    if "infrastructure_failure" in statuses:
        return "INFRASTRUCTURE_INSTABILITY"
    if len(observations) < min_repetitions:
        return "INSUFFICIENT_REPETITIONS"
    if statuses == {"passed"}:
        return "STABLE_OBSERVED_PASS"
    if len(statuses) == 1:
        return "STABLE_OBSERVED_FAILURE"
    return "MIXED_OUTCOMES"
