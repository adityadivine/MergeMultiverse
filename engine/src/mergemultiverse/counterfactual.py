"""Counterfactual revert laboratory and abandoned branch transplantation (M11)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .universe import UniversePlan, UniverseResult, construct_universe


@dataclass(frozen=True)
class RevertComparison:
    """Comparison of historical omission vs. present-state revert."""

    repository_id: str
    base: str
    original_changes: tuple[str, ...]
    target_change: str
    omission_result: UniverseResult
    revert_result: UniverseResult
    trees_match: bool | None
    limitation: str

    def to_portable(self) -> dict[str, object]:
        return {
            "version": "1",
            "repository_id": self.repository_id,
            "base": self.base,
            "original_changes": list(self.original_changes),
            "target_change": self.target_change,
            "omission": self.omission_result.to_portable(),
            "revert": self.revert_result.to_portable(),
            "trees_match": self.trees_match,
            "limitation": self.limitation,
        }


def compare_omission_and_revert(
    repository: Path,
    base: str,
    changes: tuple[str, ...],
    target_change: str,
    *,
    repository_id: str = "00000000-0000-0000-0000-000000000000",
) -> RevertComparison:
    """Compare omitting target_change from history vs keeping full sequence."""
    omitted = tuple(c for c in changes if c != target_change)
    omission_plan = UniversePlan(repository_id=repository_id, base=base, changes=omitted)
    full_plan = UniversePlan(repository_id=repository_id, base=base, changes=changes)

    omission_res = construct_universe(repository, omission_plan)
    revert_res = construct_universe(repository, full_plan)

    trees_match: bool | None = None
    if omission_res.tree is not None and revert_res.tree is not None:
        trees_match = omission_res.tree == revert_res.tree

    return RevertComparison(
        repository_id=repository_id,
        base=base,
        original_changes=changes,
        target_change=target_change,
        omission_result=omission_res,
        revert_result=revert_res,
        trees_match=trees_match,
        limitation=(
            "Historical omission replays without target_change; full-sequence result "
            "represents the baseline for comparing explicit revert operations. "
            "Does not prove sole causation."
        ),
    )


def transplant_abandoned_branch(
    repository: Path,
    target_base: str,
    branch_commits: tuple[str, ...],
    *,
    repository_id: str = "00000000-0000-0000-0000-000000000000",
) -> UniverseResult:
    """Replay an abandoned branch's commit sequence onto a target base revision."""
    plan = UniversePlan(
        repository_id=repository_id,
        base=target_base,
        changes=branch_commits,
    )
    return construct_universe(repository, plan)
