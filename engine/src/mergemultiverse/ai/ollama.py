"""Optional loopback-only Ollama provider client (M16)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

from ..history import HistoryError

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_MAX_RESPONSE_BYTES = 1 * 1024 * 1024


def validate_ollama_base_url(base_url: str) -> str:
    """Restrict Ollama connections strictly to loopback HTTP/HTTPS."""
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise HistoryError("Ollama URL must use http or https.")
    if parsed.hostname not in _ALLOWED_HOSTS:
        raise HistoryError("Ollama URL must target a loopback host (no cloud fallback).")
    return base_url.rstrip("/")


@dataclass(frozen=True)
class OllamaStatus:
    available: bool
    models: tuple[str, ...]
    error: str | None = None


class OllamaProvider:
    """Loopback-only Ollama provider; never auto-downloads models."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434", *, timeout: int = 10) -> None:
        self.base_url = validate_ollama_base_url(base_url)
        self.timeout = timeout

    def check_status(self) -> OllamaStatus:
        url = f"{self.base_url}/api/tags"
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as resp:  # noqa: S310
                raw = resp.read(_MAX_RESPONSE_BYTES)
            payload = json.loads(raw.decode("utf-8"))
            models = tuple(
                str(m["name"])
                for m in payload.get("models", ())
                if isinstance(m, dict) and "name" in m
            )
            return OllamaStatus(available=True, models=models)
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            return OllamaStatus(available=False, models=(), error=str(exc))
