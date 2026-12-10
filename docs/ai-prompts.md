# AI Prompts Log

Prompts used across planning, building, adversarial reviews, and bug-fix verification.

---

## Planning & Architecture (Pre-code)

### 1. Initial Architecture & 12-Hour Plan
> "Read `brief.md` (Assignment 10 — Asset Lending). Design a modular monolith (FastAPI + PostgreSQL + React/Mantine/TypeScript), DB-level invariants (`one_open_loan_per_item` partial unique index, append-only `loan_events` trigger, `alert_dismissals` keyed by `loan_id`), API contract, and a 3 days × 4 hours build plan."
- **Outcome:** Produced the initial blueprint and build plan (`v1`).

### 2. Adversarial Design Review (caught real bugs before coding)
> "Adversarially review plan `v1` against `brief.md` before writing code. Look for untestable SQL `now()` assumptions, UTC vs local timezone off-by-one bugs on due dates and weekly boundaries, member data privacy leaks, race conditions, and free-tier deployment gotchas."
- **What went wrong in `v1` & changed (`v1` → `v2`):**
  1. `v1` used SQL `now()` and `due_at timestamptz` → reversed to injected `Clock` (`:now` / `:today`) and `due_date date` in `APP_TIMEZONE`.
  2. `v1` exposed every loan on an item page and borrower names in conflict errors → restricted via the Part B visibility matrix (`B2`).
  3. `v1` lacked item-level missing state after a loan was marked lost → added `items.missing_since` + catalogue availability expression.
  4. `v1` deferred `one_open_loan_per_item` and used shared test DB state → shipped the partial index in migration `0003` with rollback-per-test fixtures and a deterministic lock test.
  5. Added `X-Requested-With: fetch` CSRF middleware, aligned `issued` filter to include overdue, added CI OpenAPI type-drift check, and added Neon `pool_pre_ping`/`pool_recycle`.

### 3. Antigravity Kickoff & Plan Consolidation (Day 1, Block 1.1)
> "Read `AGENTS.md`, `planning/brief.md`, `planning/PROJECT-PLAN.md` and `planning/ASSET-LENDING-BLUEPRINT.md`. Summarise the architecture and Part B decisions, flag anything ambiguous or contradicting the brief, check system requirements, and consolidate the commit plan to ~25–30 commits while preserving full functionality."
- **Outcome:** Audited Windows/WSL2/Docker/Python 3.12/Node 22 environment and consolidated the 50 micro-commits into 30 logical commits across Days 1–3.

---

## Day 1 Execution (Blocks 1.2–1.6)

### 4. Backend Skeleton, Postgres, Frontend Typegen & Auth (Blocks 1.2–1.4)
> "Build Block 1.2 (FastAPI skeleton, `Clock`, `config.py`, `db.py`, Docker Compose Postgres 16, Alembic + rollback-per-test `conftest.py`, CI), Block 1.3 (Vite/React/Mantine, OpenAPI codegen + CI drift check), and Block 1.4 (migrations `0001_users_sessions`, Argon2id, SHA-256 session cookies, CSRF middleware, rate limiter, Login UI + role nav)."
- **What broke & was fixed:**
  1. `alembic.ini` omitted `qualname` under `[logger_sqlalchemy]` and `[logger_alembic]`, causing `KeyError: 'qualname'` on `alembic upgrade head`; added `qualname`, `path_separator = os`, and `tzdata` for Windows `ZoneInfo`.
  2. Made `get_engine()` lazy and validated `Settings` in FastAPI `lifespan` so `dump_openapi.py` runs in CI without `DATABASE_URL`.
  3. Calling `with db.begin():` inside routes failed with `InvalidRequestError: A transaction is already begun` once auth queries triggered SQLAlchemy `autobegin`. Moved the unit-of-work transaction into `get_db()` and wrapped test `client` requests in `conftest.py` savepoints.

### 5. Walking Skeleton Deploy & Day 1 Review (Blocks 1.5–1.6)
> "Add multi-stage `Dockerfile`, SPA fallback, idempotent `seed.py`, deploy to Render + Neon Singapore, verify both roles in an incognito browser, and run the Day 1 review against Goal 1."
- **What broke & was fixed:**
  1. Switched `Dockerfile` `CMD` to JSON form (`CMD ["sh", "-c", "exec uvicorn ..."]`).
  2. Refreshed GitHub CLI auth with `workflow` scope so CI workflow pushes succeeded.
  3. Live browser verification caught that signing out from `/items` left `state.from=/items` in `RequireAuth`; fixed in `e7cf964`.

---

## Day 2 Execution (Blocks 2.1–2.3)

### 6. Catalogue, Custodians, Loan State Machine & DB Invariants (Blocks 2.1–2.3)
> "Implement Block 2.1 (migration `0002_items_custodians`, CRUD, archive/restore, custodians, `GET /api/users?role=`) and Block 2.2 (pure `domain/loan_rules.py`, migration `0003_loans_events` with `one_open_loan_per_item` and `forbid_mutation()` triggers, conditional `UPDATE ... RETURNING` services, concurrency/trigger/IDOR tests, and Catalogue/ItemDetail/LoanDetail UI). Then run the Day 2 review against Goals 2, 3, 4, 5, and 9."
- **What was caught & refined:**
  1. Defined `loan_status_enum` / `loan_event_type_enum` directly in `models.py` to avoid circular imports with `domain/loan_rules.py`.
  2. Isolated `test_concurrent_requests_only_one_open_loan_survives` in an ephemeral database (`asset_lending_conc_test`) so committed concurrency rows never pollute rollback-per-test counts.
  3. Verified `POST /api/items/{id}/found` handles empty bodies (`body: LoanActionNoteRequest | None = None`).

---

## Day 3 Execution & Pre-Submission Audit (Blocks 3.1–3.8)

### 7. Search, Bulk Actions, Dashboard, Alerts & Seed (Blocks 3.1–3.7)
> "Implement Blocks 3.1–3.7 continuously: `GET /api/loans` search/filter/sort/paginate + URL-synced `LoansPage`; UTF-8/BOM CSV import + `samples/*.csv` + `ImportPage`; savepoint bulk return + formula-safe CSV export; timezone-aware `GET /api/dashboard` + 8-week chart; migration `0004_alert_dismissals` + re-alert clock test + nav badge; advancing-clock `seed.py` v2; and Day 3 review against Goals 6, 7, 8, and 10."
- **What broke & was fixed:**
  1. `test_loans_list.py` called `fixed_clock.advance(...)` before matching `FixedClock.set(...)` in `conftest.py`.
  2. First `test_dashboard.py` run hit PostgreSQL `DatatypeMismatch: CASE types loan_status and character varying cannot be matched` in `_effective_status_expr`; fixed with `else_=cast(Loan.status, Text)`.
  3. Advancing `FixedClock` 20 days forward expired the 7-day `session_id` cookie (`401`), confirming session expiry honors `Clock`.

### 8. Pre-Submission Code & Mobile Audit Fix Pass (Block 3.8)
> "Fix all audit findings before submitting: mobile navbar Burger collapse in `AppLayout.tsx`, savepoint-wrapped `update_item` duplicate-code 409, `Depends(get_db, scope='function')` so responses never precede DB commit (pinned `fastapi>=0.121`), non-local Postgres host guard in `conftest.py`, column-named CSV errors + line-isolated unclosed quotes in `csv_rows.py`, `RequestValidationError` 422 `{code, message}` handler, `_ensure_item_borrowable` locking on `issue_loan`, sorted lock order in `bulk_return_loans`, proportional dashboard bar heights + clear `Issued (on time)` label, catalogue error alert, removing temporary `/api/librarian-check`, and correcting `plan.md` & `ai-prompts.md`."
- **Outcome:** Fixed all 13 functional, concurrency, validation, UX, and documentation findings and added regression tests for each.
