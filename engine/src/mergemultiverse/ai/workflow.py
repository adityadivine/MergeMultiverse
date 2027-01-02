"""Bounded, checkpointed agentic investigation workflow with human approval gate (M19)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from ..history import HistoryError


@dataclass(frozen=True)
class WorkflowState:
    thread_id: str
    question: str
    step: str  # start | retrieve | evaluate | await_approval | complete | cancelled
    iterations: int
    max_iterations: int
    retrieved_evidence_ids: tuple[str, ...]
    proposed_experiment: dict[str, object] | None = None
    approved_by_human: bool = False
    answer: str | None = None


class CheckpointedInvestigationWorkflow:
    """SQLite-checkpointed state machine enforcing bounds and human approval gates."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS checkpoints (
                    thread_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL
                )
                """
            )

    def save(self, state: WorkflowState) -> None:
        payload = {
            "thread_id": state.thread_id,
            "question": state.question,
            "step": state.step,
            "iterations": state.iterations,
            "max_iterations": state.max_iterations,
            "retrieved_evidence_ids": list(state.retrieved_evidence_ids),
            "proposed_experiment": state.proposed_experiment,
            "approved_by_human": state.approved_by_human,
            "answer": state.answer,
        }
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO checkpoints (thread_id, state_json) VALUES (?, ?)",
                (state.thread_id, json.dumps(payload, sort_keys=True)),
            )

    def load(self, thread_id: str) -> WorkflowState:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT state_json FROM checkpoints WHERE thread_id = ?",
                (thread_id,),
            ).fetchone()
        if row is None:
            raise HistoryError("Checkpoint not found.")
        data = json.loads(row[0])
        return WorkflowState(
            thread_id=data["thread_id"],
            question=data["question"],
            step=data["step"],
            iterations=int(data["iterations"]),
            max_iterations=int(data["max_iterations"]),
            retrieved_evidence_ids=tuple(data["retrieved_evidence_ids"]),
            proposed_experiment=data.get("proposed_experiment"),
            approved_by_human=bool(data.get("approved_by_human", False)),
            answer=data.get("answer"),
        )

    def propose_experiment(
        self,
        state: WorkflowState,
        experiment_plan: dict[str, object],
    ) -> WorkflowState:
        """Pause workflow for explicit human approval; agent cannot self-approve."""
        updated = WorkflowState(
            thread_id=state.thread_id,
            question=state.question,
            step="await_approval",
            iterations=state.iterations + 1,
            max_iterations=state.max_iterations,
            retrieved_evidence_ids=state.retrieved_evidence_ids,
            proposed_experiment=experiment_plan,
            approved_by_human=False,
            answer=state.answer,
        )
        self.save(updated)
        return updated

    def grant_human_approval(self, thread_id: str, approver: str) -> WorkflowState:
        if not approver.strip() or approver.strip().lower() in {"ai", "agent", "assistant", "llm"}:
            raise HistoryError("Only a human maintainer may approve a proposed experiment.")
        state = self.load(thread_id)
        if state.step != "await_approval":
            raise HistoryError("Workflow is not awaiting approval.")
        updated = WorkflowState(
            thread_id=state.thread_id,
            question=state.question,
            step="complete",
            iterations=state.iterations,
            max_iterations=state.max_iterations,
            retrieved_evidence_ids=state.retrieved_evidence_ids,
            proposed_experiment=state.proposed_experiment,
            approved_by_human=True,
            answer="Experiment proposal approved by human maintainer.",
        )
        self.save(updated)
        return updated
