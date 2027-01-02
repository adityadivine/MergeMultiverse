"""Loopback-only local API primitives, auth, DNS-rebinding guards, jobs, and SSE (M13)."""

from __future__ import annotations

import hmac
import json
import secrets
from collections import deque
from dataclasses import dataclass, field
from threading import Lock

from .history import HistoryError

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})
MAX_REQUEST_BYTES = 2 * 1024 * 1024  # 2 MiB
MAX_JOB_EVENTS = 500


def generate_session_token() -> str:
    """Create a fresh ephemeral loopback session token."""
    return secrets.token_urlsafe(32)


def validate_host_header(host: str) -> bool:
    """Reject non-loopback Host headers to prevent DNS rebinding."""
    if not host or any(ch.isspace() for ch in host):
        return False
    # Strip optional port
    if host.startswith("["):
        end = host.find("]")
        if end == -1:
            return False
        hostname = host[: end + 1].lower()
    else:
        hostname = host.split(":", 1)[0].lower()
    return hostname in LOOPBACK_HOSTS


def validate_origin(origin: str | None, allowed_origins: frozenset[str]) -> bool:
    """Allow requests with no Origin (CLI) or an exact allowlisted origin."""
    if origin is None:
        return True
    return origin in allowed_origins


def verify_bearer_token(auth_header: str | None, expected_token: str) -> bool:
    """Constant-time verification of Bearer session token."""
    if not auth_header or not auth_header.startswith("Bearer "):
        return False
    provided = auth_header[7:]
    return hmac.compare_digest(provided, expected_token)


def format_sse_event(
    *,
    event_id: int,
    event_type: str,
    data: dict[str, object],
) -> str:
    """Format a bounded Server-Sent Events message."""
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"))
    safe_type = "".join(ch for ch in event_type if ch.isalnum() or ch in {"_", "-"})
    return f"id: {event_id}\nevent: {safe_type}\ndata: {payload}\n\n"


@dataclass
class JobRecord:
    """Durable state of a bounded local experiment/analysis job."""

    job_id: str
    kind: str
    status: str = "queued"  # queued | running | completed | cancelled | failed
    cancelled: bool = False
    events: deque[tuple[int, str, dict[str, object]]] = field(
        default_factory=lambda: deque(maxlen=MAX_JOB_EVENTS)
    )
    next_event_id: int = 1


class JobManager:
    """Thread-safe bounded job queue with cancellation and SSE event buffering."""

    def __init__(self, *, max_active_jobs: int = 16) -> None:
        if max_active_jobs < 1:
            raise HistoryError("max_active_jobs must be at least 1.")
        self._max_active = max_active_jobs
        self._jobs: dict[str, JobRecord] = {}
        self._lock = Lock()

    def submit(self, kind: str) -> JobRecord:
        with self._lock:
            active = sum(1 for j in self._jobs.values() if j.status in {"queued", "running"})
            if active >= self._max_active:
                raise HistoryError("Job queue capacity reached.")
            job_id = secrets.token_hex(12)
            record = JobRecord(job_id=job_id, kind=kind)
            self._append_event_locked(record, "status", {"status": "queued"})
            self._jobs[job_id] = record
            return record

    def _append_event_locked(
        self,
        record: JobRecord,
        event_type: str,
        data: dict[str, object],
    ) -> None:
        record.events.append((record.next_event_id, event_type, data))
        record.next_event_id += 1

    def transition(
        self, job_id: str, new_status: str, detail: dict[str, object] | None = None
    ) -> None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise HistoryError("Job not found.")
            if record.cancelled and new_status == "running":
                return
            record.status = new_status
            payload: dict[str, object] = {"status": new_status}
            if detail:
                payload.update(detail)
            self._append_event_locked(record, "status", payload)

    def cancel(self, job_id: str) -> JobRecord:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise HistoryError("Job not found.")
            record.cancelled = True
            if record.status in {"queued", "running"}:
                record.status = "cancelled"
                self._append_event_locked(record, "status", {"status": "cancelled"})
            return record

    def stream_sse(self, job_id: str, *, since_id: int = 0) -> list[str]:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise HistoryError("Job not found.")
            return [
                format_sse_event(event_id=eid, event_type=etype, data=data)
                for eid, etype, data in record.events
                if eid > since_id
            ]
