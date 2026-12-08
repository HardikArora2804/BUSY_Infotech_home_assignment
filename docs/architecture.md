# Architecture (Day 1 Draft)

## Moving Pieces & Where Each Runs

```text
Browser (React 19 + Vite + Mantine + TanStack Query)
   │  same-origin HTTPS fetch, HttpOnly session_id cookie + X-Requested-With: fetch
   ▼
Render Docker Web Service (Single Container, Singapore)
   ├── StaticFiles / SPA fallback  → serves built Vite bundle (./static) & index.html
   ├── FastAPI api/                → thin sync handlers, Pydantic v2 validation, OpenAPI schema
   ├── auth/                       → Argon2id hashing, SHA-256 session tokens, CSRF & rate limit
   ├── domain/                     → pure Python rules (added Day 2–3, zero I/O)
   ├── services/                   → transactional use-cases taking (db, actor, now, ...)
   └── SQLAlchemy 2.0 + psycopg 3  → pool_pre_ping=True, pool_recycle=240, pool_size=5
   │
   ▼
Neon PostgreSQL 16 (ap-southeast-1, Singapore)
   └── extensions (citext, pg_trgm), constraints, partial unique index & triggers (Day 2)
```

- **Local development:** Docker Compose runs `postgres:16`, FastAPI runs via `uvicorn`, and Vite proxies `/api/*` to `:8000` so same-origin cookie semantics match production.
- **CI (GitHub Actions):** Runs `ruff check .`, `alembic upgrade head`, and `pytest -q` against a `postgres:16` service container, plus regenerates `backend/openapi.json` and `frontend/src/api/schema.d.ts` and fails on drift before `npm run build`.

## How They Talk to Each Other
- **Contract:** `backend/scripts/dump_openapi.py` emits `backend/openapi.json` directly from `app.openapi()` (without needing a running DB), and `openapi-typescript` generates `frontend/src/api/schema.d.ts` for `openapi-fetch`.
- **Auth & CSRF:** Login returns a `Set-Cookie` (`session_id`, `HttpOnly; SameSite=Lax; Secure` in prod). Every mutating `/api/*` call requires `X-Requested-With: fetch`, injected globally by `frontend/src/api/client.ts`.
- **Unit of work & errors:** `get_db()` opens one transaction per request (`session.begin()`); services never commit, and `DomainError(code, message, http_status)` maps uniformly to `{code, message}` JSON responses.

## Representative Request Path End-to-End
*(To be completed in Block 3.7 from the implemented loan-return path.)*

## What We Decided Not to Build
- **Separate frontend host (e.g., Vercel + Render):** Avoided cross-site cookie issues (`SameSite=None` blocked in Safari) and CORS complexity by serving the SPA from FastAPI on one origin.
- **JWTs in `localStorage`:** Avoided because stolen/logged-out tokens cannot be revoked immediately server-side; opaque hashed sessions delete cleanly on logout.
- **Microservices, Redis, WebSockets, GraphQL, event sourcing, or scheduled overdue cron jobs:** None are needed for the 10 brief goals, overdue is computed dynamically from `due_date < :today`, and each adds operational failure modes.
