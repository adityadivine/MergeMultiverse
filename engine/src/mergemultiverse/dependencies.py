"""Structural and textual change dependency discovery."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from .change import ChangeDescription, describe_change
from .commutativity import CommutativityFinding, analyze_pairwise_commutativity
from .history import HistoryError


@dataclass(frozen=True)
class DependencyEdge:
    """Evidence-backed dependency or ordering-sensitivity edge between two changes."""

    source: str
    target: str
    edge_type: str
    epistemic_status: str
    evidence: tuple[str, ...]
    universe_ids: tuple[str, ...] = ()

    def to_portable(self) -> dict[str, object]:
        """Return a JSON-serializable representation of the edge."""
        return {
            "source": self.source,
            "target": self.target,
            "edge_type": self.edge_type,
            "epistemic_status": self.epistemic_status,
            "evidence": list(self.evidence),
            "universe_ids": list(self.universe_ids),
        }


@dataclass(frozen=True)
class DependencyReport:
    """Bounded structural and textual dependency report for a set of changes."""

    base: str
    changes: tuple[str, ...]
    edges: tuple[DependencyEdge, ...]
    commutativity: tuple[CommutativityFinding, ...]

    def to_portable(self) -> dict[str, object]:
        """Return a JSON-serializable representation of the report."""
        return {
            "version": "1",
            "base": self.base,
            "changes": list(self.changes),
            "edges": [edge.to_portable() for edge in self.edges],
            "commutativity": [item.to_portable() for item in self.commutativity],
        }


def discover_structural_dependencies(
    repository: Path,
    base: str,
    changes: Sequence[str],
    *,
    repository_id: str = "00000000-0000-0000-0000-000000000000",
    max_pairs: int = 100,
    cancel: Event | None = None,
) -> DependencyReport:
    """Discover file-overlap and textual/tree ordering dependencies within max_pairs."""
    unique_changes = tuple(dict.fromkeys(changes))
    n = len(unique_changes)
    pair_count = n * (n - 1) // 2
    if pair_count > max_pairs:
        raise HistoryError(
            f"Pair count {pair_count} exceeds max_pairs budget {max_pairs}."
        )

    descriptions: dict[str, ChangeDescription] = {
        cid: describe_change(repository, repository_id, cid) for cid in unique_changes
    }
    paths_by_change: dict[str, set[str]] = {
        cid: set(desc.affected_paths) for cid, desc in descriptions.items()
    }

    edges: list[DependencyEdge] = []
    comm_findings: list[CommutativityFinding] = []

    for i in range(n):
        for j in range(i + 1, n):
            a = unique_changes[i]
            b = unique_changes[j]
            shared = sorted(paths_by_change[a] & paths_by_change[b])
            if shared:
                edges.append(
                    DependencyEdge(
                        source=a,
                        target=b,
                        edge_type="STRUCTURAL",
                        epistemic_status="STATIC_INFERENCE",
                        evidence=tuple(f"shared_path:{p}" for p in shared[:20]),
                    )
                )
            elif descriptions[a].paths_truncated or descriptions[b].paths_truncated:
                edges.append(
                    DependencyEdge(
                        source=a,
                        target=b,
                        edge_type="UNKNOWN",
                        epistemic_status="UNKNOWN",
                        evidence=("file_summary_truncated",),
                    )
                )

            comm = analyze_pairwise_commutativity(
                repository, base, a, b, repository_id=repository_id, cancel=cancel
            )
            comm_findings.append(comm)
            if comm.finding == "ONE_ORDER_CONFLICT":
                if comm.status_ab == "constructed" and comm.status_ba == "conflict":
                    # B -> A conflicts, A -> B succeeds: B depends on A
                    edges.append(
                        DependencyEdge(
                            source=b,
                            target=a,
                            edge_type="TEXTUAL",
                            epistemic_status="DETERMINISTIC_FINDING",
                            evidence=tuple(f"conflict_path:{p}" for p in comm.conflicts_ba)
                            or ("order_dependent_conflict",),
                            universe_ids=(comm.plan_ab_id, comm.plan_ba_id),
                        )
                    )
                else:
                    # A -> B conflicts, B -> A succeeds: A depends on B
                    edges.append(
                        DependencyEdge(
                            source=a,
                            target=b,
                            edge_type="TEXTUAL",
                            epistemic_status="DETERMINISTIC_FINDING",
                            evidence=tuple(f"conflict_path:{p}" for p in comm.conflicts_ab)
                            or ("order_dependent_conflict",),
                            universe_ids=(comm.plan_ab_id, comm.plan_ba_id),
                        )
                    )
            elif comm.finding == "BOTH_DIFFERENT_TREES":
                edges.append(
                    DependencyEdge(
                        source=a,
                        target=b,
                        edge_type="TEXTUAL",
                        epistemic_status="DETERMINISTIC_FINDING",
                        evidence=(f"tree_ab:{comm.tree_ab}", f"tree_ba:{comm.tree_ba}"),
                        universe_ids=(comm.plan_ab_id, comm.plan_ba_id),
                    )
                )

    return DependencyReport(
        base=base,
        changes=unique_changes,
        edges=tuple(edges),
        commutativity=tuple(comm_findings),
    )
