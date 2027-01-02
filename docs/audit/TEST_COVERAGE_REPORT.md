# Test Coverage Report

Verified in isolated `python:3.13-bookworm` container (`--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--user 65534:65534`, `--memory 1g`, `--cpus 2`, `--pids-limit 128`):

- M05 (`test_commutativity.py`, `test_dependencies.py`): **4 passed** (0.84s). Ruff & mypy clean.
- M06 (`test_experiment.py`): **5 passed** (0.29s). Ruff & mypy clean.
- M07 (`test_adapters.py`): **5 passed** (0.18s). Ruff & mypy clean.
- M08–M12 (`test_comparison.py`, `test_interactions.py`, `test_minimization.py`, `test_counterfactual.py`, `test_storage.py`): **9 passed** (0.68s). Ruff & mypy clean.
- M13, M15 reports, M16–M19 AI (`test_api.py`, `test_reports.py`, `test_ai.py`): **9 passed** (0.74s). Ruff & mypy clean.

Frontend (`apps/web`): Vitest tests updated in `App.test.tsx`; verified by GitHub Actions `web` job upon PR push.
- M13 live loopback HTTP server (`test_server.py`): **2 passed** (0.80s, real loopback HTTP + Bearer auth + job cancel + SSE). Ruff & mypy clean.
