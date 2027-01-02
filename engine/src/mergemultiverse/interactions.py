"""Higher-order change interaction detection (M09)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations

from .history import HistoryError


@dataclass(frozen=True)
class InteractionFinding:
    """Observed interaction where a combination fails despite passing smaller subsets."""

    changes: tuple[str, ...]
    order_sensitive: bool
    failure_fingerprint: str | None
    tested_subsets: int
    epistemic_status: str
    minimality_verified: bool
    notes: str

    def to_portable(self) -> dict[str, object]:
        return {
            "version": "1",
            "changes": list(self.changes),
            "order_sensitive": self.order_sensitive,
            "failure_fingerprint": self.failure_fingerprint,
            "tested_subsets": self.tested_subsets,
            "epistemic_status": self.epistemic_status,
            "minimality_verified": self.minimality_verified,
            "notes": self.notes,
        }


def detect_higher_order_interactions(
    changes: Sequence[str],
    oracle: Callable[[tuple[str, ...]], tuple[str, str | None]],
    *,
    max_order: int = 3,
    max_evaluations: int = 200,
) -> tuple[InteractionFinding, ...]:
    """Explore subsets up to max_order and flag failures whose proper subsets all passed.

    oracle(subset) returns (status, failure_fingerprint), where status is
    'passed' | 'failed' | 'infrastructure_failure'.
    """
    unique = tuple(dict.fromkeys(changes))
    if max_order < 2 or max_order > 5:
        raise HistoryError("max_order must be between 2 and 5.")
    if max_evaluations < 1:
        raise HistoryError("max_evaluations must be at least 1.")

    results: dict[tuple[str, ...], tuple[str, str | None]] = {}
    evaluations = 0
    findings: list[InteractionFinding] = []

    for size in range(1, min(len(unique), max_order) + 1):
        for combo in combinations(unique, size):
            if evaluations >= max_evaluations:
                return tuple(findings)
            status, fp = oracle(combo)
            results[combo] = (status, fp)
            evaluations += 1

            if size >= 2 and status == "failed":
                proper_subsets = [
                    sub
                    for k in range(1, size)
                    for sub in combinations(combo, k)
                ]
                all_tested = all(sub in results for sub in proper_subsets)
                if all_tested and all(results[sub][0] == "passed" for sub in proper_subsets):
                    findings.append(
                        InteractionFinding(
                            changes=combo,
                            order_sensitive=True,
                            failure_fingerprint=fp,
                            tested_subsets=len(proper_subsets),
                            epistemic_status="EXPERIMENTAL_FINDING",
                            minimality_verified=True,
                            notes=(
                                f"All {len(proper_subsets)} tested proper subsets passed "
                                f"while the {size}-change combination failed."
                            ),
                        )
                    )
    return tuple(findings)
