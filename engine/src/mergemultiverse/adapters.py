"""Language and build adapters for controlled, offline-ready experiment execution."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .history import HistoryError


@dataclass(frozen=True)
class AdapterPlan:
    """Declared ecosystem adapter commands separating dependency prep from execution."""

    adapter: str
    ecosystem: str
    required_tools: tuple[str, ...]
    prep_commands: tuple[tuple[str, ...], ...]
    build_commands: tuple[tuple[str, ...], ...]
    test_commands: tuple[tuple[str, ...], ...]
    limitations: tuple[str, ...]

    def to_portable(self) -> dict[str, object]:
        return {
            "version": "1",
            "adapter": self.adapter,
            "ecosystem": self.ecosystem,
            "required_tools": list(self.required_tools),
            "prep_commands": [list(c) for c in self.prep_commands],
            "build_commands": [list(c) for c in self.build_commands],
            "test_commands": [list(c) for c in self.test_commands],
            "limitations": list(self.limitations),
        }


@dataclass(frozen=True)
class TestCounts:
    """Structured test summary counts parsed from adapter output."""

    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    parsed: bool = False

    def to_portable(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "errors": self.errors,
            "parsed": self.parsed,
        }


def detect_adapters(workspace: Path) -> tuple[AdapterPlan, ...]:
    """Detect supported Python and JS/TS project layouts without executing repository code."""
    root = workspace.resolve()
    if not root.is_dir():
        raise HistoryError("Workspace path is not a directory.")
    plans: list[AdapterPlan] = []
    if (root / "pyproject.toml").is_file() or (root / "requirements.txt").is_file():
        plans.append(build_python_plan(root))
    if (root / "package.json").is_file():
        plans.append(build_node_plan(root))
    return tuple(plans)


def build_python_plan(workspace: Path) -> AdapterPlan:
    """Build a Python adapter plan separating dependency preparation from offline tests."""
    has_uv_lock = (workspace / "uv.lock").is_file()
    has_pyproject = (workspace / "pyproject.toml").is_file()
    if has_uv_lock:
        prep: tuple[tuple[str, ...], ...] = (("uv", "sync", "--frozen", "--no-dev"),)
        test_cmds: tuple[tuple[str, ...], ...] = (("uv", "run", "--offline", "pytest", "-q"),)
        tools: tuple[str, ...] = ("python3", "uv", "pytest")
    elif has_pyproject:
        prep = (("python3", "-m", "pip", "install", "--no-deps", "-e", "."),)
        test_cmds = (("python3", "-m", "pytest", "-q"),)
        tools = ("python3", "pytest")
    else:
        prep = (("python3", "-m", "pip", "install", "-r", "requirements.txt"),)
        test_cmds = (("python3", "-m", "pytest", "-q"),)
        tools = ("python3", "pytest")
    return AdapterPlan(
        adapter="python",
        ecosystem="python",
        required_tools=tools,
        prep_commands=prep,
        build_commands=(),
        test_commands=test_cmds,
        limitations=(
            "Dependency installation requires a separate approved preparation stage or "
            "prepopulated offline cache.",
            "Native extension builds may require system headers absent from minimal images.",
        ),
    )


def build_node_plan(workspace: Path) -> AdapterPlan:
    """Build a JS/TS adapter plan using lockfile-aware commands."""
    has_pnpm = (workspace / "pnpm-lock.yaml").is_file()
    has_npm = (workspace / "package-lock.json").is_file()
    scripts: dict[str, object] = {}
    pkg_path = workspace / "package.json"
    if pkg_path.is_file() and pkg_path.stat().st_size <= 1_048_576:
        try:
            raw = json.loads(pkg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("scripts"), dict):
                scripts = raw["scripts"]
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            scripts = {}

    if has_pnpm:
        prep: tuple[tuple[str, ...], ...] = (("pnpm", "install", "--frozen-lockfile"),)
        runner = ("pnpm", "run")
        tools: tuple[str, ...] = ("node", "pnpm")
    elif has_npm:
        prep = (("npm", "ci", "--ignore-scripts"),)
        runner = ("npm", "run")
        tools = ("node", "npm")
    else:
        prep = (("npm", "install", "--ignore-scripts"),)
        runner = ("npm", "run")
        tools = ("node", "npm")

    build_cmds: tuple[tuple[str, ...], ...] = (
        ((*runner, "build"),) if "build" in scripts else ()
    )
    test_cmds: tuple[tuple[str, ...], ...] = (
        ((*runner, "test"),) if "test" in scripts else ()
    )
    return AdapterPlan(
        adapter="node",
        ecosystem="javascript-typescript",
        required_tools=tools,
        prep_commands=prep,
        build_commands=build_cmds,
        test_commands=test_cmds,
        limitations=(
            "Lifecycle scripts are disabled by default during npm preparation.",
            "Network-disabled execution requires a prebuilt node_modules or offline store.",
        ),
    )


def build_custom_plan(
    *,
    build_commands: tuple[tuple[str, ...], ...] = (),
    test_commands: tuple[tuple[str, ...], ...] = (),
) -> AdapterPlan:
    """Build an explicit argument-array custom adapter plan."""
    if not build_commands and not test_commands:
        raise HistoryError("Custom adapter requires at least one build or test command.")
    for cmd in (*build_commands, *test_commands):
        if not cmd or any(not isinstance(part, str) or "\x00" in part for part in cmd):
            raise HistoryError("Adapter commands must be non-empty argument arrays.")
    return AdapterPlan(
        adapter="custom",
        ecosystem="custom",
        required_tools=(),
        prep_commands=(),
        build_commands=build_commands,
        test_commands=test_commands,
        limitations=("Custom commands carry no ecosystem-specific parsing guarantees.",),
    )


_PYTEST_PART = re.compile(r"(\d+)\s+(passed|failed|skipped|error|errors)\b")


def parse_pytest_summary(output: str) -> TestCounts:
    """Extract summary counts from pytest stdout without crashing on arbitrary output."""
    passed = failed = skipped = errors = 0
    matched = False
    for line in reversed(output.splitlines()[-40:]):
        hits = _PYTEST_PART.findall(line)
        if hits:
            matched = True
            for count_s, kind in hits:
                count = int(count_s)
                if kind == "passed":
                    passed = count
                elif kind == "failed":
                    failed = count
                elif kind == "skipped":
                    skipped = count
                elif kind in {"error", "errors"}:
                    errors = count
            break
    return TestCounts(
        passed=passed,
        failed=failed,
        skipped=skipped,
        errors=errors,
        parsed=matched,
    )


_INFRA_MARKERS = (
    "no module named",
    "command not found",
    "temporary failure in name resolution",
    "network is unreachable",
    "permission denied",
    "cannot allocate memory",
    "docker: error response",
)


def classify_execution_outcome(
    *,
    stage: str,
    exit_code: int | None,
    stderr: str = "",
    failure_kind: str | None = None,
) -> str:
    """Separate infrastructure failures from software build/test failures."""
    if failure_kind in {"infrastructure", "timeout", "cancelled"}:
        return "infrastructure_failure"
    if exit_code is None or exit_code == 137:
        return "infrastructure_failure"
    if exit_code == 0:
        return "passed"
    lowered = stderr.lower()
    if any(marker in lowered for marker in _INFRA_MARKERS):
        return "infrastructure_failure"
    if stage == "build":
        return "build_conflict"
    if stage == "test":
        return "test_conflict"
    return "software_failure"
