"""Tests for isolated container experiment planning, approval, and execution."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from mergemultiverse.experiment import (
    ExperimentApproval,
    ExperimentPlan,
    build_container_args,
    execute_experiment,
    verify_approval,
)
from mergemultiverse.history import HistoryError

REPO_ID = "11111111-1111-1111-1111-111111111111"


def test_plan_digest_is_deterministic_and_sensitive_to_changes() -> None:
    p1 = ExperimentPlan(
        repository_id=REPO_ID,
        universe_id="u1",
        commands=(("pytest", "-q"),),
        container_image="python:3.13-bookworm@sha256:13fd93ea",
    )
    p2 = ExperimentPlan(
        repository_id=REPO_ID,
        universe_id="u1",
        commands=(("pytest", "-q"),),
        container_image="python:3.13-bookworm@sha256:13fd93ea",
    )
    p3 = ExperimentPlan(
        repository_id=REPO_ID,
        universe_id="u1",
        commands=(("pytest", "-k", "x"),),
        container_image="python:3.13-bookworm@sha256:13fd93ea",
    )
    assert p1.plan_digest == p2.plan_digest
    assert p1.plan_digest != p3.plan_digest


def test_modified_plan_invalidates_approval() -> None:
    p1 = ExperimentPlan(
        repository_id=REPO_ID,
        universe_id="u1",
        commands=(("pytest",),),
        container_image="python:3.13-bookworm@sha256:13fd93ea",
    )
    approval = ExperimentApproval(
        plan_digest=p1.plan_digest,
        approved_by="maintainer@example.com",
        approved_at="2027-01-02T00:00:00Z",
    )
    verify_approval(p1, approval)

    p2 = ExperimentPlan(
        repository_id=REPO_ID,
        universe_id="u1",
        commands=(("pytest", "-v"),),
        container_image="python:3.13-bookworm@sha256:13fd93ea",
    )
    with pytest.raises(HistoryError, match="invalidate approval"):
        verify_approval(p2, approval)


def test_ai_cannot_grant_approval() -> None:
    with pytest.raises(HistoryError, match="AI agents cannot"):
        ExperimentApproval(
            plan_digest="a" * 64,
            approved_by="ai",
            approved_at="2027-01-02T00:00:00Z",
        )


def test_build_container_args_enforces_hardening(tmp_path: Path) -> None:
    plan = ExperimentPlan(
        repository_id=REPO_ID,
        universe_id="u1",
        commands=(("python3", "-m", "pytest"),),
        container_image="python:3.13-bookworm@sha256:13fd93ea",
    )
    args = build_container_args(plan, tmp_path)
    assert "--network" in args and "none" in args
    assert "--cap-drop=ALL" in args
    assert "--security-opt=no-new-privileges" in args
    assert "--read-only" in args
    assert "65534:65534" in args


def test_execute_experiment_never_falls_back_to_host(tmp_path: Path) -> None:
    plan = ExperimentPlan(
        repository_id=REPO_ID,
        universe_id="u1",
        commands=(("echo", "hi"),),
        container_image="python:3.13-bookworm@sha256:13fd93ea",
    )
    approval = ExperimentApproval(
        plan_digest=plan.plan_digest,
        approved_by="maintainer",
        approved_at="2027-01-02T00:00:00Z",
    )
    with patch("mergemultiverse.experiment.subprocess.run", side_effect=OSError("no docker")):
        res = execute_experiment(plan, approval, tmp_path)
    assert res.status == "infrastructure_error"
    assert res.failure_kind == "infrastructure"
