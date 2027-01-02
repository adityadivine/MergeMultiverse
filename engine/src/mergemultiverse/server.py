"""Loopback-only HTTP server with auth, DNS-rebinding defenses, jobs, and SSE (M13)."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .api import (
    LOOPBACK_HOSTS,
    MAX_REQUEST_BYTES,
    JobManager,
    generate_session_token,
    validate_host_header,
    validate_origin,
    verify_bearer_token,
)
from .history import HistoryError


class MergeMultiverseServer(ThreadingHTTPServer):
    """Threading HTTP server restricted strictly to loopback addresses."""

    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        session_token: str | None = None,
        allowed_origins: frozenset[str] = frozenset(),
        job_manager: JobManager | None = None,
    ) -> None:
        host, _port = server_address
        if host not in LOOPBACK_HOSTS:
            raise HistoryError("Server must bind strictly to a loopback address.")
        self.session_token = session_token or generate_session_token()
        self.allowed_origins = allowed_origins
        self.job_manager = job_manager or JobManager()
        super().__init__(server_address, _RequestHandler)


class _RequestHandler(BaseHTTPRequestHandler):
    server: MergeMultiverseServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        origin = self.headers.get("Origin")
        if origin is not None and validate_origin(origin, self.server.allowed_origins):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def _check_security(self, *, require_auth: bool) -> bool:
        host = self.headers.get("Host", "")
        if not validate_host_header(host):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "invalid_host_header"})
            return False
        origin = self.headers.get("Origin")
        if not validate_origin(origin, self.server.allowed_origins):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "origin_not_allowed"})
            return False
        if require_auth and not verify_bearer_token(
            self.headers.get("Authorization"), self.server.session_token
        ):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
            return False
        return True

    def do_OPTIONS(self) -> None:  # noqa: N802
        if not self._check_security(require_auth=False):
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        origin = self.headers.get("Origin")
        if origin is not None and validate_origin(origin, self.server.allowed_origins):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Vary", "Origin")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            if not self._check_security(require_auth=False):
                return
            self._send_json(HTTPStatus.OK, {"status": "ok", "mode": "connected"})
            return

        if not self._check_security(require_auth=True):
            return

        if self.path == "/capabilities":
            self._send_json(
                HTTPStatus.OK,
                {
                    "engine": "mergemultiverse",
                    "version": "0.1.0",
                    "loopback_only": True,
                    "sse_supported": True,
                    "ai_optional": True,
                },
            )
            return

        if self.path.startswith("/events/"):
            job_id = self.path[len("/events/") :]
            try:
                events = self.server.job_manager.stream_sse(job_id)
            except HistoryError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "job_not_found"})
                return
            body = "".join(events).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_security(require_auth=True):
            return
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
            return
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "payload_too_large"})
            return
        body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_json"})
            return
        if not isinstance(payload, dict):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "expected_json_object"})
            return

        if self.path == "/jobs":
            kind = str(payload.get("kind", "noop"))
            try:
                record = self.server.job_manager.submit(kind)
            except HistoryError as exc:
                self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"error": str(exc)})
                return
            self._send_json(
                HTTPStatus.CREATED,
                {"job_id": record.job_id, "kind": record.kind, "status": record.status},
            )
            return

        if self.path.startswith("/jobs/") and self.path.endswith("/cancel"):
            job_id = self.path[len("/jobs/") : -len("/cancel")]
            try:
                record = self.server.job_manager.cancel(job_id)
            except HistoryError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "job_not_found"})
                return
            self._send_json(HTTPStatus.OK, {"job_id": record.job_id, "status": record.status})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    session_token: str | None = None,
    allowed_origins: frozenset[str] = frozenset(),
) -> MergeMultiverseServer:
    """Create a loopback-only local engine server."""
    return MergeMultiverseServer(
        (host, port),
        session_token=session_token,
        allowed_origins=allowed_origins,
    )
