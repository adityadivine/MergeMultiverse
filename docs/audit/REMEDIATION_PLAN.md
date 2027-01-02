# Remediation Plan (Pre-1.0)

1. **Container execution verification (SEC-01)**: With explicit maintainer approval, run end-to-end synthetic untrusted-repo build/test experiments in hardened Docker/Podman containers and verify adversarial escape/resource-limit cases.
2. **Connected loopback HTTP server**: Wrap `api.py` primitives in a live FastAPI/Uvicorn loopback server enforcing Host/Origin/Bearer auth and SSE streaming on every route; connect `apps/web` Connected Mode.
3. **Optional local AI live smoke tests**: Install optional `langchain`, `langgraph`, `sentence-transformers`, `faiss-cpu`, and test against an existing local Ollama model.
4. **Live GitHub API verification**: Verify `github.py` metadata/history/PR adapters against live public API responses.
5. **License review (SEC-03)**: Complete MPL-2.0 `pathspec` notice and redistribution review.
6. **Benchmarks & E2E**: Record hardware-grounded benchmarks and run Playwright + axe-core accessibility suite.
