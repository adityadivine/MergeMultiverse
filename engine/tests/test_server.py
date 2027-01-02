"""Integration tests for live loopback HTTP server (no mocks)."""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request

import pytest

from mergemultiverse.history import HistoryError
from mergemultiverse.server import create_server


def test_rejects_non_loopback_bind() -> None:
    with pytest.raises(HistoryError, match="loopback"):
        create_server(host="0.0.0.0", port=0)


@pytest.mark.skipif(
    os.environ.get("MM_OFFLINE_NETWORK_TEST") == "1",
    reason="loopback interface is DOWN inside unshare --net offline CI namespace",
)
def test_live_loopback_auth_jobs_cancel_and_sse() -> None:
    srv = create_server(
        host="127.0.0.1",
        port=0,
        session_token="test-secret-token",
        allowed_origins=frozenset({"http://127.0.0.1:5173"}),
    )
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        # Health works without token
        with urllib.request.urlopen(f"{base}/health", timeout=5) as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8"))["status"] == "ok"

        # Capabilities requires Bearer token
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base}/capabilities", timeout=5)
        assert exc_info.value.code == 401

        req = urllib.request.Request(
            f"{base}/capabilities",
            headers={"Authorization": "Bearer test-secret-token"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert json.loads(resp.read().decode("utf-8"))["sse_supported"] is True

        # Create job
        create_req = urllib.request.Request(
            f"{base}/jobs",
            data=json.dumps({"kind": "commutativity"}).encode("utf-8"),
            headers={
                "Authorization": "Bearer test-secret-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(create_req, timeout=5) as resp:
            assert resp.status == 201
            job = json.loads(resp.read().decode("utf-8"))
        job_id = job["job_id"]

        # Cancel job
        cancel_req = urllib.request.Request(
            f"{base}/jobs/{job_id}/cancel",
            data=b"{}",
            headers={
                "Authorization": "Bearer test-secret-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(cancel_req, timeout=5) as resp:
            assert json.loads(resp.read().decode("utf-8"))["status"] == "cancelled"

        # Stream SSE events
        sse_req = urllib.request.Request(
            f"{base}/events/{job_id}",
            headers={"Authorization": "Bearer test-secret-token"},
        )
        with urllib.request.urlopen(sse_req, timeout=5) as resp:
            assert "text/event-stream" in resp.headers.get("Content-Type", "")
            sse_body = resp.read().decode("utf-8")
            assert "event: status" in sse_body
            assert "cancelled" in sse_body
    finally:
        srv.shutdown()
        srv.server_close()
