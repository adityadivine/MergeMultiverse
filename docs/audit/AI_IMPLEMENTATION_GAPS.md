# AI Implementation Gaps

- **M16 (`ai/ollama.py`)**: Loopback URL validation and status check implemented and tested. Live model inference not verified (`ENVIRONMENT_BLOCKED`: no local model installed/approved).
- **M17 (`ai/retrieval.py`)**: Secret-redacting SQLite FTS5 keyword index with strict `timestamp <= cutoff_timestamp` historical cutoff implemented and tested. Sentence Transformers embeddings and FAISS vector index are deferred optional extras.
- **M18 (`ai/grounding.py`)**: Citation existence check and epistemic classification guard implemented and tested. Full LangChain chain integration requires installing optional `langchain` deps.
- **M19 (`ai/workflow.py`)**: SQLite-checkpointed state machine with human approval gate implemented and tested. Full LangGraph runner requires installing optional `langgraph` deps.
