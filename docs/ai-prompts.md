# AI Prompts Log

## Planning & Architecture (Pre-code)

### 1. Initial Architecture & 12-Hour Plan
- **Goal:** Turn the Assignment 10 brief into a concrete 3-day architecture, schema, and build plan.
- **Prompt summary:** Planned the modular monolith architecture (FastAPI + React/Mantine + PostgreSQL), DB-level invariants (partial unique index, append-only `loan_events` trigger, `alert_dismissals` keyed by `loan_id`), and 12-hour block schedule (`plan-v1`).
- **Outcome:** Produced the initial blueprint and build plan (`v1`).

### 2. Adversarial Design Review (caught real bugs before coding)
- **Goal:** Stress-test `v1` against the brief for timezone bugs, privacy leaks, race/test flaws, and deployment risks.
- **What went wrong in v1 / what changed (`v1` → `v2`):**
  1. `v1` used SQL `now()` and `due_at timestamptz`, making time untestable in Python and introducing timezone off-by-one bugs → reversed to injected `Clock` (`:now`/`:today`) and `due_date date`.
  2. `v1` exposed every loan on an item page and borrower names in conflict errors → restricted via the visibility matrix.
  3. `v1` lacked item-level missing state after a loan was marked lost → added `items.missing_since` + availability status.
  4. `v1` deferred the partial unique index and used shared test DB state → shipped index in migration `0003` with rollback-per-test fixture + deterministic lock test.
  5. Added CSRF header protection, `issued` includes overdue alignment, OpenAPI type-drift CI check, and Neon `pool_pre_ping`/`pool_recycle`.

### 3. Antigravity Kickoff & Plan Consolidation (Day 1, Block 1.1)
- **Prompt:** Audited `AGENTS.md`, brief, plan, and blueprint; flagged brief/plan ambiguities (member item history visibility, archiving `requested` items, librarian borrowers/notes on cancel, `date_trunc` TZ alignment, concurrency test isolation, CI OpenAPI init without `DATABASE_URL`), verified local environment (`Python 3.12.10`, `Node 22.23.5`, `WSL 2` with `.wslconfig`, `Docker 29.10.1`), and consolidated commits to a clean 29-commit plan.

---

## Day 1 Execution (Blocks 1.2–1.6)

### 4. Backend Skeleton, Postgres & CI (Block 1.2)
- **What was built:** FastAPI app, `Clock`, `config.py` URL normaliser, `db.py`, `DomainError`, `docker-compose.yml` (`postgres:16`), Alembic setup, rollback-per-test `conftest.py`, and GitHub Actions backend job.
- **What broke & was fixed:** `alembic.ini` omitted `qualname` under `[logger_sqlalchemy]` and `[logger_alembic]`, causing `KeyError: 'qualname'` on `alembic upgrade head`; added `qualname` + `path_separator = os` and `tzdata` for Windows `ZoneInfo`.

### 5. Frontend Skeleton & OpenAPI Typegen (Block 1.3)
- **What was built:** React 19 + Vite + Mantine + TanStack Query + React Router + `openapi-fetch` client with `X-Requested-With: fetch`, `dump_openapi.py`, and CI drift check (`git diff --exit-code`).
- **What was adjusted:** Made `get_engine()` lazy and validated `Settings` in FastAPI `lifespan` so `dump_openapi.py` works in CI without `DATABASE_URL` set, and added `*.tsbuildinfo` to `.gitignore` in the next commit.

### 6. Auth, Sessions, Roles & CSRF (Block 1.4)
- **What was built:** Migration `0001_users_sessions` (`citext`, `pg_trgm`, `(email::text)` trigram index), Argon2id hashing + dummy-hash equalization, SHA-256 session cookies (`7-day` TTL), `X-Requested-With` CSRF middleware, `5 failed / 5 min` clock-wired rate limiter, auth tests, and Login UI + role-based nav.
- **What went wrong & was fixed:** Calling `with db.begin():` inside routes failed with `InvalidRequestError: A transaction is already begun on this Session` once prior queries triggered SQLAlchemy 2.0 `autobegin` (which would also break any authenticated `POST` after `current_user`). Moved the unit-of-work transaction into `get_db()` (`with Session(...) as session, session.begin():`) and wrapped test `client` requests in `conftest.py` savepoints. Also avoided `EmailStr` so no extra `email-validator` dependency was added outside the fixed stack.

### 7. Walking Skeleton Deploy & Live Verification (Block 1.5–1.6)
- **What was built:** Multi-stage `Dockerfile`, SPA fallback (`/assets`, `index.html`, `/api/*` 404), idempotent `seed.py` v1, Render + Neon Singapore deployment, and end-to-end live browser verification.
- **What broke & was fixed:**
  1. Docker BuildKit warned on shell-form `CMD` (`JSONArgsRecommended`); switched to JSON `CMD ["sh", "-c", "exec uvicorn ..."]`.
  2. GitHub rejected the first `git push` because the OAuth token lacked `workflow` scope for `.github/workflows/ci.yml`; refreshed `gh auth` with `-s workflow`.
  3. Local Reliance Jio DNS refused queries for `*.aws.neon.tech` (`Errno 11001`); switched Windows DNS to `1.1.1.1` / `8.8.8.8` with DoH so `alembic` and `seed` succeeded against Neon.
  4. Live browser verification caught that signing out from `/items` left `state.from=/items` in `RequireAuth`, redirecting the next logged-in user to the previous user's route; fixed in `e7cf964`.
