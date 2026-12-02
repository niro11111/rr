# nexus-api

FastAPI service + background worker for INSTINCT NEXUS.

```bash
uv sync
uv run uvicorn nexus.main:app --reload --port 8000   # API (+ in-process worker in dev)
uv run python -m nexus.workers.runner                # standalone worker (production)
uv run ruff check . && uv run pytest -q              # lint + tests
```

Configuration is via `NEXUS_*` environment variables (see `nexus/config.py` and the root `.env.example`).
OpenAPI docs: http://localhost:8000/docs
