"""Pairwise change commutativity analysis."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Event

from .universe import UniversePlan, UniverseResult, construct_universe

COMMUTATIVITY_FINDINGS = frozenset({
    "BOTH_IDENTICAL_TREES",
    "BOTH_DIFFERENT_TREES",
    "ONE_ORDER_CONFLICT",
    "BOTH_ORDERS_CONFLICT",
    "INSUFFICIENT_EVIDENCE",
})


@dataclass(frozen=True)
class CommutativityFinding:
    """Result of comparing A -> B and B -> A from a pinned base commit."""

    base: str
    change_a: str
    change_b: str
    finding: str
    textual_commutative: bool
    tree_commutative: bool
    epistemic_status: str
    plan_ab_id: str
    plan_ba_id: str
    status_ab: str
    status_ba: str
    tree_ab: str | None
    tree_ba: str | None
    conflicts_ab: tuple[str, ...]
    conflicts_ba: tuple[str, ...]
    scope_note: str

    def to_portable(self) -> dict[str, object]:
        """Return a JSON-serializable representation of the finding."""
        return {
            "version": "1",
            "base": self.base,
            "change_a": self.change_a,
            "change_b": self.change_b,
            "finding": self.finding,
            "textual_commutative": self.textual_commutative,
            "tree_commutative": self.tree_commutative,
            "epistemic_status": self.epistemic_status,
            "plan_ab_id": self.plan_ab_id,
            "plan_ba_id": self.plan_ba_id,
            "status_ab": self.status_ab,
            "status_ba": self.status_ba,
            "tree_ab": self.tree_ab,
            "tree_ba": self.tree_ba,
            "conflicts_ab": list(self.conflicts_ab),
            "conflicts_ba": list(self.conflicts_ba),
            "scope_note": self.scope_note,
        }


def _classify(res_ab: UniverseResult, res_ba: UniverseResult) -> tuple[str, bool, bool, str]:
    s_ab, s_ba = res_ab.status, res_ba.status
    if s_ab == "constructed" and s_ba == "constructed":
        if res_ab.tree is not None and res_ab.tree == res_ba.tree:
            return "BOTH_IDENTICAL_TREES", True, True, "DETERMINISTIC_FINDING"
        return "BOTH_DIFFERENT_TREES", True, False, "DETERMINISTIC_FINDING"
    if (s_ab == "conflict" and s_ba == "constructed") or (
        s_ab == "constructed" and s_ba == "conflict"
    ):
        return "ONE_ORDER_CONFLICT", False, False, "DETERMINISTIC_FINDING"
    if s_ab == "conflict" and s_ba == "conflict":
        return "BOTH_ORDERS_CONFLICT", False, False, "DETERMINISTIC_FINDING"
    return "INSUFFICIENT_EVIDENCE", False, False, "INCONCLUSIVE"


def analyze_pairwise_commutativity(
    repository: Path,
    base: str,
    change_a: str,
    change_b: str,
    *,
    repository_id: str = "00000000-0000-0000-0000-000000000000",
    cancel: Event | None = None,
) -> CommutativityFinding:
    """Construct A -> B and B -> A from base and classify textual/tree commutativity."""
    plan_ab = UniversePlan(
        repository_id=repository_id,
        base=base,
        changes=(change_a, change_b),
    )
    plan_ba = UniversePlan(
        repository_id=repository_id,
        base=base,
        changes=(change_b, change_a),
    )
    res_ab = construct_universe(repository, plan_ab, cancel=cancel)
    res_ba = construct_universe(repository, plan_ba, cancel=cancel)
    finding, textual, tree_eq, epistemic = _classify(res_ab, res_ba)
    return CommutativityFinding(
        base=base,
        change_a=change_a,
        change_b=change_b,
        finding=finding,
        textual_commutative=textual,
        tree_commutative=tree_eq,
        epistemic_status=epistemic,
        plan_ab_id=plan_ab.identity,
        plan_ba_id=plan_ba.identity,
        status_ab=res_ab.status,
        status_ba=res_ba.status,
        tree_ab=res_ab.tree,
        tree_ba=res_ba.tree,
        conflicts_ab=tuple(c.path for c in res_ab.conflicts),
        conflicts_ba=tuple(c.path for c in res_ba.conflicts),
        scope_note=(
            "Scoped to Git textual replay and resulting tree identity; "
            "does not establish build, test, or behavioural equivalence."
        ),
    )
