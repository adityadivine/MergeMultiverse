"""Bounded candidate generation; no repository code or universe is executed."""
from __future__ import annotations

import hashlib
import math
import time
from dataclasses import dataclass
from functools import lru_cache
from threading import Event

from mergemultiverse.history import HistoryError
from mergemultiverse.universe import UniversePlan


@dataclass(frozen=True)
class Constraint:
    before: int
    after: int
    origin: str


@dataclass(frozen=True)
class SearchResult:
    plan_id: str
    strategy: str
    seed: int | None
    algorithm: str
    unconstrained_space: int
    eligible_space: int | None
    constraints: tuple[Constraint, ...]
    candidates: tuple[tuple[str, ...], ...]
    candidate_plan_ids: tuple[str, ...]
    stop_reason: str
    coverage: str
    considered: int
    max_candidates: int
    max_seconds: float


class _Stopped(Exception):
    pass


def generate_candidates(
    plan: UniversePlan, *, strategy: str, constraints: tuple[Constraint, ...] = (),
    seed: int | None = None, max_candidates: int = 100, max_seconds: float = 5,
    cancel: Event | None = None,
) -> SearchResult:
    """Generate deterministic, bounded orderings; indexes in constraints are one-based."""
    size = len(plan.changes)
    if not 1 <= size <= 12 or len(set(plan.changes)) != size:
        raise HistoryError("Search requires 1 to 12 distinct changes.")
    if strategy not in {"exhaustive", "pairwise", "sampled"}:
        raise HistoryError("Unknown search strategy.")
    if strategy == "pairwise" and size != 2:
        raise HistoryError("Pairwise search requires exactly two changes.")
    if type(max_candidates) is not int or not 1 <= max_candidates <= 1000:
        raise HistoryError("Candidate budget must be between 1 and 1000.")
    if (isinstance(max_seconds, bool) or not isinstance(max_seconds, (int, float))
            or not 0.01 <= max_seconds <= 30 or not math.isfinite(max_seconds)):
        raise HistoryError("Time budget must be between 0.01 and 30 seconds.")
    if strategy == "sampled":
        if type(seed) is not int or not 0 <= seed < 2**64:
            raise HistoryError("Sampling requires an unsigned 64-bit seed.")
    elif seed is not None:
        raise HistoryError("A seed is only supported for sampled search.")
    if len(constraints) > size * (size - 1):
        raise HistoryError("Too many ordering constraints.")
    predecessors = [0] * size
    seen: set[tuple[int, int]] = set()
    for edge in constraints:
        if (type(edge.before) is not int or type(edge.after) is not int
                or not 1 <= edge.before <= size or not 1 <= edge.after <= size
                or edge.before == edge.after or (edge.before, edge.after) in seen):
            raise HistoryError("Invalid or duplicate ordering constraint.")
        if edge.origin not in {"user", "structural", "observed"}:
            raise HistoryError("Heuristic or unknown constraints cannot prune search.")
        seen.add((edge.before, edge.after))
        predecessors[edge.after - 1] |= 1 << (edge.before - 1)

    start = time.monotonic()
    deadline = start + max_seconds
    reason = ""

    def budget() -> None:
        nonlocal reason
        if cancel is not None and cancel.is_set():
            reason = "cancelled"
            raise _Stopped
        if time.monotonic() >= deadline:
            reason = "time_budget"
            raise _Stopped

    full = (1 << size) - 1

    @lru_cache(maxsize=4096)
    def count(mask: int) -> int:
        budget()
        if mask == full:
            return 1
        return sum(count(mask | (1 << index)) for index in range(size)
                   if not mask & (1 << index) and predecessors[index] & mask == predecessors[index])

    eligible: int | None = None
    selected: list[tuple[str, ...]] = []
    plan_ids: list[str] = []
    parents = {operation.commit: operation.mainline for operation in plan.operations}

    def record(ordering: tuple[int, ...]) -> None:
        candidate = tuple(plan.changes[index] for index in ordering)
        selections = tuple((index, parent) for index, commit in enumerate(candidate, start=1)
                           if (parent := parents[commit]) is not None)
        candidate_plan = UniversePlan(plan.repository_id, plan.base, candidate, plan.reference,
                                      operation_mainlines=selections)
        selected.append(candidate)
        plan_ids.append(candidate_plan.identity)

    considered = 0
    total = math.factorial(size)
    algorithm = "topological-lexicographic-v1"
    try:
        eligible = count(0)
        if eligible == 0:
            raise HistoryError("Ordering constraints contain a cycle.")
        if strategy == "sampled":
            algorithm = "affine-factoradic-v1"
            assert seed is not None
            digest = hashlib.sha256(f"mergemultiverse-search-v1:{seed}".encode("ascii")).digest()
            offset = int.from_bytes(digest[:16], "big") % total
            step = int.from_bytes(digest[16:], "big") % total or 1
            while math.gcd(step, total) != 1:
                budget()
                step = (step + 1) % total or 1
            max_scans = min(total, max(1000, max_candidates * 20))
            for iteration in range(max_scans):
                budget()
                rank = (offset + step * iteration) % total
                pool = list(range(size))
                ordering: list[int] = []
                for remaining in range(size, 0, -1):
                    unit = math.factorial(remaining - 1)
                    position, rank = divmod(rank, unit)
                    ordering.append(pool.pop(position))
                considered += 1
                mask = 0
                valid = True
                for index in ordering:
                    if predecessors[index] & mask != predecessors[index]:
                        valid = False
                        break
                    mask |= 1 << index
                if valid:
                    record(tuple(ordering))
                    if len(selected) >= max_candidates or len(selected) == eligible:
                        break
            reason = ("space_exhausted" if considered == total or len(selected) == eligible else
                      "candidate_budget" if len(selected) >= max_candidates else "scan_budget")
        else:
            def walk(mask: int, ordering: tuple[int, ...]) -> None:
                nonlocal considered
                budget()
                if len(selected) >= max_candidates:
                    return
                if mask == full:
                    considered += 1
                    record(ordering)
                    return
                for index in range(size):
                    if (not mask & (1 << index)
                            and predecessors[index] & mask == predecessors[index]):
                        walk(mask | (1 << index), (*ordering, index))
                        if len(selected) >= max_candidates:
                            return

            walk(0, ())
            reason = "space_exhausted" if len(selected) == eligible else "candidate_budget"
    except _Stopped:
        pass
    coverage = ("exhaustive" if strategy != "sampled" and reason == "space_exhausted" else
                "sampled" if strategy == "sampled" else "partial")
    return SearchResult(plan.identity, strategy, seed, algorithm, total, eligible, constraints,
                        tuple(selected), tuple(plan_ids), reason, coverage, considered,
                        max_candidates, max_seconds)
