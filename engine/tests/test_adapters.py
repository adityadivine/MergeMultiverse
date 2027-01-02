"""Tests for M07 language and build adapters."""

from __future__ import annotations

from pathlib import Path

import pytest

from mergemultiverse.adapters import (
    build_custom_plan,
    classify_execution_outcome,
    detect_adapters,
    parse_pytest_summary,
)
from mergemultiverse.history import HistoryError


def test_detect_python_uv_adapter(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    plans = detect_adapters(tmp_path)
    assert len(plans) == 1
    assert plans[0].adapter == "python"
    assert ("uv", "sync", "--frozen", "--no-dev") in plans[0].prep_commands
    assert ("uv", "run", "--offline", "pytest", "-q") in plans[0].test_commands


def test_detect_node_pnpm_and_npm_adapters(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        '{"name":"demo","scripts":{"build":"vite build","test":"vitest run"}}',
        encoding="utf-8",
    )
    (tmp_path / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
    plans = detect_adapters(tmp_path)
    assert len(plans) == 1
    assert plans[0].adapter == "node"
    assert ("pnpm", "install", "--frozen-lockfile") in plans[0].prep_commands
    assert ("pnpm", "run", "build") in plans[0].build_commands
    assert ("pnpm", "run", "test") in plans[0].test_commands


def test_custom_adapter_validation() -> None:
    with pytest.raises(HistoryError, match="at least one"):
        build_custom_plan()
    plan = build_custom_plan(test_commands=(("make", "test"),))
    assert plan.adapter == "custom"


def test_parse_pytest_summary() -> None:
    counts = parse_pytest_summary("...\n12 passed, 2 failed, 1 skipped in 0.45s\n")
    assert counts.parsed is True
    assert (counts.passed, counts.failed, counts.skipped, counts.errors) == (12, 2, 1, 0)
    empty = parse_pytest_summary("no summary here\n")
    assert empty.parsed is False


def test_classify_execution_outcome_separates_infra_from_software() -> None:
    assert (
        classify_execution_outcome(stage="test", exit_code=0) == "passed"
    )
    assert (
        classify_execution_outcome(stage="test", exit_code=1, stderr="AssertionError")
        == "test_conflict"
    )
    assert (
        classify_execution_outcome(stage="build", exit_code=2, stderr="SyntaxError")
        == "build_conflict"
    )
    assert (
        classify_execution_outcome(stage="test", exit_code=137)
        == "infrastructure_failure"
    )
    assert (
        classify_execution_outcome(
            stage="test", exit_code=1, stderr="ModuleNotFoundError: No module named 'foo'"
        )
        == "infrastructure_failure"
    )
    assert (
        classify_execution_outcome(
            stage="test", exit_code=None, failure_kind="timeout"
        )
        == "infrastructure_failure"
    )
