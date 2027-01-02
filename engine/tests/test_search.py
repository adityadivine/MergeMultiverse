import json
from pathlib import Path
from threading import Event

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from mergemultiverse.cli import app
from mergemultiverse.history import HistoryError
from mergemultiverse.search import Constraint, generate_candidates
from mergemultiverse.universe import UniversePlan

ID = "f6e2e1c4-93ba-4591-81ca-35c5594beabd"
BASE = "a" * 40
CHANGES = ("b" * 40, "c" * 40, "d" * 40)


def test_exhaustive_search_enumerates_and_reports_bounds() -> None:
    plan = UniversePlan(ID, BASE, CHANGES)
    all_results = generate_candidates(plan, strategy="exhaustive")
    assert all_results.unconstrained_space == all_results.eligible_space == 6
    assert len(set(all_results.candidates)) == 6
    assert all_results.coverage == "exhaustive" and all_results.stop_reason == "space_exhausted"
    assert all_results.candidate_plan_ids == tuple(
        UniversePlan(ID, BASE, candidate).identity for candidate in all_results.candidates
    )
    partial = generate_candidates(plan, strategy="exhaustive", max_candidates=2)
    assert partial.candidates == all_results.candidates[:2]
    assert partial.coverage == "partial" and partial.stop_reason == "candidate_budget"
    assert partial.considered == 2


def test_constraints_and_pairwise_do_not_invent_exhaustiveness() -> None:
    plan = UniversePlan(ID, BASE, CHANGES)
    edge = Constraint(1, 2, "user")
    result = generate_candidates(plan, strategy="exhaustive", constraints=(edge,))
    assert result.unconstrained_space == 6 and result.eligible_space == 3
    assert result.coverage == "exhaustive" and len(result.candidates) == 3
    assert all(candidate.index(CHANGES[0]) < candidate.index(CHANGES[1])
               for candidate in result.candidates)
    with pytest.raises(HistoryError, match="cycle"):
        generate_candidates(plan, strategy="exhaustive",
                            constraints=(edge, Constraint(2, 1, "observed")))
    with pytest.raises(HistoryError, match="Heuristic"):
        generate_candidates(plan, strategy="exhaustive",
                            constraints=(Constraint(1, 2, "heuristic"),))
    pair = generate_candidates(UniversePlan(ID, BASE, CHANGES[:2]), strategy="pairwise")
    assert pair.candidates == (CHANGES[:2], tuple(reversed(CHANGES[:2])))
    assert pair.coverage == "exhaustive"


def test_sampling_is_seeded_bounded_and_never_called_exhaustive() -> None:
    plan = UniversePlan(ID, BASE, CHANGES)
    first = generate_candidates(plan, strategy="sampled", seed=17, max_candidates=4)
    second = generate_candidates(plan, strategy="sampled", seed=17, max_candidates=4)
    assert first == second
    assert first.coverage == "sampled" and first.stop_reason == "candidate_budget"
    assert len(first.candidates) == len(set(first.candidates)) == 4
    assert first.considered == 4 and first.algorithm == "affine-factoradic-v1"
    full = generate_candidates(plan, strategy="sampled", seed=17, max_candidates=10)
    assert full.coverage == "sampled" and full.stop_reason == "space_exhausted"
    assert len(full.candidates) == 6


def test_reordered_plans_preserve_operation_mainlines() -> None:
    plan = UniversePlan(ID, BASE, CHANGES, mainlines=((CHANGES[1], 2),))
    result = generate_candidates(plan, strategy="exhaustive")
    for candidate, identity in zip(result.candidates, result.candidate_plan_ids, strict=True):
        position = candidate.index(CHANGES[1]) + 1
        reordered = UniversePlan(ID, BASE, candidate, operation_mainlines=((position, 2),))
        assert reordered.identity == identity
    assert plan.identity in result.candidate_plan_ids


def test_cancellation_and_invalid_inputs_are_explicit() -> None:
    plan = UniversePlan(ID, BASE, CHANGES)
    cancelled = Event()
    cancelled.set()
    result = generate_candidates(plan, strategy="exhaustive", cancel=cancelled)
    assert result.stop_reason == "cancelled" and result.coverage == "partial"
    assert result.eligible_space is None and result.candidates == ()
    for kwargs in ({"strategy": "sampled"}, {"strategy": "sampled", "seed": True},
                   {"strategy": "exhaustive", "max_candidates": 0},
                   {"strategy": "exhaustive", "max_seconds": float("nan")},
                   {"strategy": "exhaustive", "max_seconds": 10**1000},
                   {"strategy": "pairwise"}):
        with pytest.raises(HistoryError):
            generate_candidates(plan, **kwargs)
    with pytest.raises(HistoryError, match="distinct"):
        generate_candidates(UniversePlan(ID, BASE, (CHANGES[0], CHANGES[0])),
                            strategy="exhaustive")


def test_time_budget_can_interrupt_before_space_count(monkeypatch: pytest.MonkeyPatch) -> None:
    from mergemultiverse import search

    ticks = iter((0.0, 1.0))
    monkeypatch.setattr(search.time, "monotonic", lambda: next(ticks))
    result = generate_candidates(UniversePlan(ID, BASE, CHANGES), strategy="exhaustive",
                                 max_seconds=0.01)
    assert result.stop_reason == "time_budget" and result.coverage == "partial"
    assert result.eligible_space is None and not result.candidates


def test_search_cli_emits_candidates_without_building(tmp_path) -> None:
    plan = UniversePlan(ID, BASE, CHANGES)
    path = tmp_path / "plan.json"
    path.write_bytes(plan.canonical_bytes())
    result = CliRunner().invoke(app, ["search-plan", str(path), "--strategy", "sampled",
                                     "--seed", "18446744073709551615", "--max-candidates", "2",
                                     "--constraint", "1:2:user"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    schema_path = (Path(__file__).resolve().parents[2]
                   / "packages/contracts/schemas/search-result-v1.json")
    Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8"))).validate(data)
    assert data["version"] == "1" and data["seed"] == "18446744073709551615"
    assert data["max_candidates"] == 2 and data["max_seconds"] == 5
    assert data["plan_id"] == plan.identity and data["coverage"] == "sampled"
    assert all(candidate.index(CHANGES[0]) < candidate.index(CHANGES[1])
               for candidate in data["candidates"])
