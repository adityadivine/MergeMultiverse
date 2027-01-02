"""Opt-in live Ollama smoke test (never downloads models or falls back to cloud)."""

from __future__ import annotations

import sys

from mergemultiverse.ai.ollama import OllamaProvider


def main() -> int:
    provider = OllamaProvider()
    status = provider.check_status()
    if not status.available:
        print(f"SKIPPED: Ollama unavailable at {provider.base_url} ({status.error})")
        return 0
    print(f"AVAILABLE: models={list(status.models)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
