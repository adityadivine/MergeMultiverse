"""Isolated container experiment planning, approval, and execution."""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .history import HistoryError


@dataclass(frozen=True)
class ExperimentPlan:
    """Immutable experiment plan with canonical SHA-256 digest."""

    repository_id: str
    universe_id: str
    commands: tuple[tuple[str, ...], ...]
    container_image: str
    network_policy: str = "none"
    cpu_limit: float = 1.0
    memory_mb: int = 512
    pids_limit: int = 64
    timeout_seconds: int = 60
    read_only_root: bool = True
    env: tuple[tuple[str, str], ...] = ()
    expected_artifacts: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        try:
            UUID(self.repository_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise HistoryError("Repository identity must be a UUID.") from exc
        if not self.universe_id or not self.commands:
            raise HistoryError("ExperimentPlan requires universe_id and at least one command.")
        if not self.container_image.strip():
            raise HistoryError("ExperimentPlan requires a pinned container_image.")
        if self.network_policy not in {"none"}:
            raise HistoryError("Only 'none' network_policy is permitted in M06.")
        if self.cpu_limit <= 0 or self.memory_mb < 64 or self.pids_limit < 8:
            raise HistoryError("Invalid container resource limits.")
        if self.timeout_seconds < 1 or self.timeout_seconds > 3600:
            raise HistoryError("timeout_seconds must be between 1 and 3600.")

    @property
    def plan_digest(self) -> str:
        """Canonical SHA-256 digest of the immutable plan."""
        payload = {
            "version": "1",
            "repository_id": self.repository_id,
            "universe_id": self.universe_id,
            "commands": [list(cmd) for cmd in self.commands],
            "container_image": self.container_image,
            "network_policy": self.network_policy,
            "cpu_limit": self.cpu_limit,
            "memory_mb": self.memory_mb,
            "pids_limit": self.pids_limit,
            "timeout_seconds": self.timeout_seconds,
            "read_only_root": self.read_only_root,
            "env": [list(pair) for pair in self.env],
            "expected_artifacts": list(self.expected_artifacts),
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    def to_portable(self) -> dict[str, object]:
        """Return a JSON-serializable representation including plan_digest."""
        return {
            "version": "1",
            "plan_digest": self.plan_digest,
            "repository_id": self.repository_id,
            "universe_id": self.universe_id,
            "commands": [list(cmd) for cmd in self.commands],
            "container_image": self.container_image,
            "network_policy": self.network_policy,
            "cpu_limit": self.cpu_limit,
            "memory_mb": self.memory_mb,
            "pids_limit": self.pids_limit,
            "timeout_seconds": self.timeout_seconds,
            "read_only_root": self.read_only_root,
            "env": [list(pair) for pair in self.env],
            "expected_artifacts": list(self.expected_artifacts),
        }


@dataclass(frozen=True)
class ExperimentApproval:
    """Explicit human approval bound to a specific plan_digest."""

    plan_digest: str
    approved_by: str
    approved_at: str

    def __post_init__(self) -> None:
        if not self.approved_by.strip():
            raise HistoryError("Approval requires a non-empty approved_by.")
        if self.approved_by.strip().lower() in {"ai", "agent", "assistant", "llm"}:
            raise HistoryError("AI agents cannot grant execution approval.")


@dataclass(frozen=True)
class ExperimentResult:
    """Result of an isolated container experiment."""

    plan_digest: str
    status: str
    exit_code: int | None
    stdout: str
    stderr: str
    failure_kind: str | None = None

    def to_portable(self) -> dict[str, object]:
        return {
            "version": "1",
            "plan_digest": self.plan_digest,
            "status": self.status,
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "failure_kind": self.failure_kind,
        }


def verify_approval(plan: ExperimentPlan, approval: ExperimentApproval) -> None:
    """Fail closed if approval does not match the exact plan_digest."""
    if approval.plan_digest != plan.plan_digest:
        raise HistoryError(
            "Experiment approval digest does not match plan_digest; "
            "modified plans invalidate approval."
        )


def preflight_container_runtime(runtime: str = "docker") -> dict[str, str]:
    """Verify container runtime availability without running untrusted code."""
    if runtime not in {"docker", "podman"}:
        raise HistoryError("Unsupported container runtime; use docker or podman.")
    try:
        proc = subprocess.run(
            [runtime, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except OSError as exc:
        raise HistoryError(f"Container runtime '{runtime}' is unavailable.") from exc
    if proc.returncode != 0:
        raise HistoryError(f"Container runtime '{runtime}' preflight failed.")
    return {"runtime": runtime, "server_version": proc.stdout.strip()}


def build_container_args(
    plan: ExperimentPlan,
    workspace_dir: Path,
    *,
    runtime: str = "docker",
) -> list[str]:
    """Build hardened, non-root, network-disabled container invocation arguments."""
    if runtime not in {"docker", "podman"}:
        raise HistoryError("Unsupported container runtime.")
    args = [
        runtime,
        "run",
        "--rm",
        "--network",
        plan.network_policy,
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user",
        "65534:65534",
        "--memory",
        f"{plan.memory_mb}m",
        "--cpus",
        str(plan.cpu_limit),
        "--pids-limit",
        str(plan.pids_limit),
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=128m",
        "-v",
        f"{workspace_dir.resolve()}:/workspace:rw",
        "-w",
        "/workspace",
    ]
    if plan.read_only_root:
        args.append("--read-only")
    for key, value in plan.env:
        args.extend(["-e", f"{key}={value}"])
    args.append(plan.container_image)
    # Execute first command as argument array
    args.extend(plan.commands[0])
    return args


def execute_experiment(
    plan: ExperimentPlan,
    approval: ExperimentApproval,
    workspace_dir: Path,
    *,
    runtime: str = "docker",
) -> ExperimentResult:
    """Execute an approved experiment in an isolated container; never fall back to host."""
    verify_approval(plan, approval)
    args = build_container_args(plan, workspace_dir, runtime=runtime)
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=plan.timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ExperimentResult(
            plan_digest=plan.plan_digest,
            status="timed_out",
            exit_code=None,
            stdout="",
            stderr="Experiment exceeded timeout_seconds.",
            failure_kind="timeout",
        )
    except OSError as exc:
        return ExperimentResult(
            plan_digest=plan.plan_digest,
            status="infrastructure_error",
            exit_code=None,
            stdout="",
            stderr=f"Container runtime error: {exc}",
            failure_kind="infrastructure",
        )
    status = "passed" if proc.returncode == 0 else "failed"
    return ExperimentResult(
        plan_digest=plan.plan_digest,
        status=status,
        exit_code=proc.returncode,
        stdout=proc.stdout[:65536],
        stderr=proc.stderr[:65536],
        failure_kind=None if proc.returncode == 0 else "experiment_nonzero_exit",
    )
