# SPEC.md — Day 17 (FS09): Debugging, Performance & Mini-Project 2

## 1. Problem Statement
Support agents and employees using the Support Ticket Platform waste time diagnosing recurring issues that have already been resolved, while the legacy monolithic synchronous backend suffers from N+1 query overhead and brittle inline debugging. We need to:
1. Establish systematic debugging workflows using **Chrome DevTools** (frontend/network breakpoints) and **VS Code Python Debugger** (conditional breakpoints, watch, call stack).
2. Refactor the backend into modular **`APIRouter`** modules (`tickets`, `auth`, `ai`) with **async SQLAlchemy 2.0 + `aiosqlite`** and eliminate an **N+1 query bottleneck** on ticket listing.
3. Deliver **Mini-Project 2: AI Knowledge-Base Search Feature ("Suggest Similar Resolved Tickets")** using dense embeddings, returning the top 3 similar resolved tickets with similarity scores in the React UI at **p95 < 1.5 s** locally and **>= 7/10** retrieval relevance.

## 2. Scope & Out of Scope
### In Scope
- Seeded frontend/network bug + Chrome DevTools breakpoint diagnosis and fix.
- Seeded backend FastAPI bug + VS Code conditional breakpoint configuration (`.vscode/launch.json`) diagnosis and fix.
- Modular FastAPI backend (`tickets`, `auth`, `ai` routers) with async SQLite persistence.
- Before/after performance load benchmark showing N+1 sync bottleneck resolution.
- Embedding-based KB similarity search (`POST /ai/similar`, `GET /tickets/{id}/similar`, `POST /ai/reindex`) with local persistent vector index (`ticket_embeddings` / Chroma-compatible store) and optional OpenAI API adapter.
- React + Vite TypeScript UI showing ticket management and Top 3 similar resolved tickets with similarity scores and query latency.
- Automated `pytest` suite, 10-query manual/automated retrieval evaluation sheet, and endpoint latency profiling.

### Out of Scope
- Multi-tenant cloud vector hosting or external managed database clusters.
- Replacing user-password auth with external SSO OAuth providers (lightweight token/role header auth retained for the `auth` router).

## 3. Actors & User Stories
1. **Support Agent**: Given an open ticket or symptom description, I click "Suggest Similar Resolved Tickets" so I can view the top 3 previously resolved tickets, their similarity scores, and resolution notes within 1.5 s.
2. **Developer / Maintainer**: Given modular `APIRouter` files (`tickets`, `auth`, `ai`) and `.vscode/launch.json`, I can attach conditional breakpoints, inspect async routes, and profile endpoint latency without N+1 queries.
3. **QA / Reviewer**: Given the evaluation harness (`eval_retrieval.py`), profiler (`profile_performance.py`), and `pytest` suite, I can reproduce the 10-query relevance score (>= 7/10) and p95 latency (< 1.5 s).

## 4. Functional Requirements & API Contract
- `POST /auth/login` & `GET /auth/me`: Lightweight role-aware auth router (`employee`, `agent`).
- `GET /tickets`: Async ticket listing with eager-loaded comment counts (no N+1), status/category filters, and response timing header `X-Process-Time-Ms`.
- `GET /tickets/{id}`, `POST /tickets`, `PATCH /tickets/{id}/status`, `POST /tickets/{id}/comments`: CRUD & workflow transitions (`open -> in_progress -> resolved -> closed`).
- `POST /ai/similar`:
  - Request: `{ "query": string, "ticket_id"?: int, "top_k": int (default 3, 1..10) }`
  - Response: `{ "query": string, "embedding_provider": string, "latency_ms": float, "suggestions": [ { "ticket_id": int, "title": string, "category": string, "resolution": string, "similarity_score": float } ] }`
- `GET /tickets/{id}/similar`: Uses ticket title + description to return top 3 similar resolved tickets (excluding `id`).
- `POST /ai/reindex`: Recomputes and persists embeddings for all `resolved` / `closed` tickets.

## 5. Non-Functional Requirements (NFRs)
- **Performance**: `POST /ai/similar` and `GET /tickets/{id}/similar` local `p95` latency `< 1500 ms` (target `< 100 ms` with cached vector index).
- **Relevance**: `>= 7/10` top-3 relevance across 10 representative support queries.
- **Reliability & Security**: Parameterized ORM queries only; Pydantic input validation (`422` on invalid input, `400` on blank query); no hardcoded API keys (read `OPENAI_API_KEY` from environment).
- **Maintainability**: Separate `routers/tickets.py`, `routers/auth.py`, `routers/ai.py`, `services/embeddings.py`, `models.py`, `schemas.py`, `database.py`.

## 6. Acceptance Criteria (Given / When / Then)
- **AC-1 (DevTools Debugging)**: Given the seeded UI filter/network bug, when inspected with a Chrome DevTools breakpoint and Network panel, the root cause is identified without `console.log`, fixed, and verified.
- **AC-2 (VS Code Debugging)**: Given the seeded backend endpoint bug, when run under `.vscode/launch.json` with a conditional breakpoint, the invalid state is caught, fixed, and covered by a regression test.
- **AC-3 (Async + N+1 Fix)**: Given 25+ tickets with comments, the refactored async endpoint using eager loading eliminates N+1 queries and reduces p95 latency measurably under concurrent load.
- **AC-4 (KB Similarity UI)**: Given a query or open ticket in React, clicking search displays the Top 3 resolved tickets with percentage similarity scores and resolution notes.
- **AC-5 (Evaluation & Tests)**: All `pytest` unit/integration tests pass, 10-query retrieval evaluation scores `>= 7/10`, and `p95 < 1.5 s`.
