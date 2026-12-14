# AGENTS.md — Day 17 (FS09: Debugging, Performance & Mini-Project 2)

## Stack
- Backend: Python 3.14, FastAPI, Uvicorn, SQLAlchemy 2.0 (async) + aiosqlite, Pydantic v2, NumPy
- Vector Search / Embeddings: Local semantic + dense vector index (`backend/app/services/embeddings.py`, ChromaDB-compatible vector store interface; supports `OPENAI_API_KEY` when provided with deterministic offline vector fallback)
- Frontend: React + Vite (TypeScript)
- Testing & Profiling: pytest, pytest-asyncio, httpx, Playwright / Chrome DevTools, custom async load profiler

## Commands
- Activate venv (Windows): `.\.venv\Scripts\Activate.ps1`
- Run backend tests: `.\.venv\Scripts\python.exe -m pytest -v backend/tests`
- Run backend server: `.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000`
- Run frontend dev server: `cd frontend; npm.cmd run dev`
- Run retrieval evaluation (10 queries): `.\.venv\Scripts\python.exe scripts/eval_retrieval.py`
- Run performance profiler (before/after & p95): `.\.venv\Scripts\python.exe scripts/profile_performance.py`

## Conventions & Guardrails
- Organize FastAPI endpoints into modular `APIRouter` files under `backend/app/routers/` (`tickets.py`, `auth.py`, `ai.py`).
- All database access must be async (`AsyncSession`) and parameterized via SQLAlchemy ORM; never interpolate user strings into SQL.
- Avoid N+1 queries; use `selectinload` / joined queries and batched/indexed vector search.
- Keep secrets out of source code and logs; read config from environment variables.
- Never ship unverified code or metrics: run pytest, evaluation, and latency profiling after edits and report exact observed numbers.
