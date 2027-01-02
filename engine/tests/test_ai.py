"""Tests for M16-M19 optional local AI subsystem."""

from __future__ import annotations

from pathlib import Path

import pytest

from mergemultiverse.ai.grounding import GroundedClaim, validate_grounded_claims
from mergemultiverse.ai.ollama import validate_ollama_base_url
from mergemultiverse.ai.retrieval import EvidenceIndex, redact_secrets
from mergemultiverse.ai.workflow import CheckpointedInvestigationWorkflow, WorkflowState
from mergemultiverse.history import HistoryError


def test_ollama_rejects_non_loopback_urls() -> None:
    assert validate_ollama_base_url("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    with pytest.raises(HistoryError, match="loopback"):
        validate_ollama_base_url("https://api.openai.com/v1")


def test_retrieval_redacts_secrets_and_enforces_historical_cutoff(tmp_path: Path) -> None:
    assert "[REDACTED]" in redact_secrets("api_key=supersecretvalue12345")
    idx = EvidenceIndex(tmp_path / "idx.sqlite3")
    idx.add_chunk(
        evidence_id="ev-old",
        repository_id="r1",
        evidence_type="commit",
        timestamp="2026-01-01T00:00:00Z",
        content="conflict in config parser with token=abcd1234efgh5678",
    )
    idx.add_chunk(
        evidence_id="ev-future",
        repository_id="r1",
        evidence_type="commit",
        timestamp="2027-01-01T00:00:00Z",
        content="conflict in config parser fixed later",
    )
    hits = idx.search("config parser", repository_id="r1", cutoff_timestamp="2026-06-01T00:00:00Z")
    assert [h.evidence_id for h in hits] == ["ev-old"]
    assert "abcd1234efgh5678" not in hits[0].content


def test_grounding_rejects_fabricated_citations_and_upgraded_claims() -> None:
    res = validate_grounded_claims(
        [
            GroundedClaim("bad cite", "AI_INTERPRETATION", ("ev-missing",)),
            GroundedClaim("upgrade", "DETERMINISTIC_FINDING", ("ev-1",)),
        ],
        known_evidence_ids={"ev-1"},
    )
    assert res.valid is False
    assert "ev-missing" in res.invalid_citations
    assert "forbidden_ai_classification:DETERMINISTIC_FINDING" in res.classification_violations


def test_workflow_checkpoint_and_human_approval_gate(tmp_path: Path) -> None:
    wf = CheckpointedInvestigationWorkflow(tmp_path / "wf.sqlite3")
    state = WorkflowState(
        thread_id="t1",
        question="Why did A+B fail?",
        step="retrieve",
        iterations=0,
        max_iterations=5,
        retrieved_evidence_ids=("ev-1",),
    )
    paused = wf.propose_experiment(state, {"universe": "u1"})
    assert paused.step == "await_approval"
    assert paused.approved_by_human is False

    # Reload from fresh instance to simulate process restart
    wf2 = CheckpointedInvestigationWorkflow(tmp_path / "wf.sqlite3")
    reloaded = wf2.load("t1")
    assert reloaded.step == "await_approval"

    with pytest.raises(HistoryError, match="human maintainer"):
        wf2.grant_human_approval("t1", "agent")

    done = wf2.grant_human_approval("t1", "aditya")
    assert done.step == "complete"
    assert done.approved_by_human is True
