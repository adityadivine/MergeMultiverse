"""Tests for M13 loopback API security guards, job manager, and SSE."""

from __future__ import annotations

import pytest

from mergemultiverse.api import (
    JobManager,
    format_sse_event,
    generate_session_token,
    validate_host_header,
    validate_origin,
    verify_bearer_token,
)
from mergemultiverse.history import HistoryError


def test_host_origin_and_bearer_security() -> None:
    assert validate_host_header("127.0.0.1:8765") is True
    assert validate_host_header("localhost:5173") is True
    assert validate_host_header("evil.example.com") is False
    assert validate_host_header("[::1]:8765") is True

    allowed = frozenset({"http://localhost:5173"})
    assert validate_origin(None, allowed) is True
    assert validate_origin("http://localhost:5173", allowed) is True
    assert validate_origin("https://evil.example", allowed) is False

    token = generate_session_token()
    assert verify_bearer_token(f"Bearer {token}", token) is True
    assert verify_bearer_token("Bearer wrong", token) is False
    assert verify_bearer_token(None, token) is False


def test_job_manager_lifecycle_cancel_and_sse() -> None:
    mgr = JobManager(max_active_jobs=1)
    j1 = mgr.submit("universe-build")
    with pytest.raises(HistoryError, match="capacity"):
        mgr.submit("second")

    mgr.transition(j1.job_id, "running", {"step": 1})
    mgr.cancel(j1.job_id)
    events = mgr.stream_sse(j1.job_id)
    assert len(events) == 3
    assert "cancelled" in events[-1]

    sse = format_sse_event(event_id=7, event_type="progress", data={"ok": True})
    assert sse == 'id: 7\nevent: progress\ndata: {"ok":true}\n\n'
