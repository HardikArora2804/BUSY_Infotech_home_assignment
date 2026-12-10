# Work Plan

## Build Order
I built the project in three progressive stages so core infrastructure and security were working early before adding advanced workflows:

1. **Setup, authentication, and early hosting:** Set up PostgreSQL 16, Alembic migrations, rollback-based `pytest` fixtures, React/Mantine, OpenAPI type generation, cookie-based login with CSRF/rate limits, and deployed the initial skeleton to Render and Neon to test cookies on a live URL early.
2. **Catalogue, custodians, and loan rules:** Built items CRUD, archiving, custodian assignments, the pure loan state machine (`loan_rules.py`), Postgres open-loan uniqueness and append-only history triggers, concurrency and authorization tests, and the item/loan screens.
3. **Search, bulk tools, dashboard, alerts, and edge-case fixes:** Built server-side loan search/filters/sorting/pagination, CSV item import (`samples/`), savepoint-isolated bulk return, CSV export, dashboard metrics and 8-week returns chart, per-loan overdue alerts, demo seeding, and mobile/edge-case fixes.

## Phases Summary

| Stage | What was built | Notes |
|---|---|---|
| Setup & CI | FastAPI skeleton, Docker Postgres, Alembic, Vite + OpenAPI typegen, GitHub Actions CI | Fixed `alembic.ini` logger config and made DB engine creation lazy so CI can dump `openapi.json` without a DB |
| Auth & Deploy | `users` and `sessions` tables, Argon2 hashing, CSRF header check, rate limit, Render + Neon deploy | Moved DB transactions into `Depends(get_db, scope="function")` so commits finish before sending HTTP responses; cleared redirect target on sign-out |
| Catalogue & Custodians | `items` and `item_custodians` tables, CRUD, archive/restore, custodian assignment | Normalised item codes (`trim + upper`), enforced librarian-only custodians (`422`), added `/api/users?role=` for pickers |
| Loan Lifecycle | `loan_rules.py`, `loans` and `loan_events` migration + triggers, concurrency & auth tests, UI | Enforced `one_open_loan_per_item`, `forbid_mutation()` triggers, isolated concurrency testing, and `Missing` / `"Mark found"` flow |
| Search & CSV Tools | Server-side `/api/loans`, URL-synced `LoansPage`, CSV import (`samples/*.csv`), bulk return & export | Added line-by-line CSV quote/column error checks, sorted bulk-return IDs to prevent deadlocks, and escaped formula characters in exported text |
| Dashboard, Alerts & Seed | Local-timezone dashboard + 8-week chart, `alert_dismissals` migration, nav badge, `seed.py` | Cast grouped `Loan.status` to `Text` in Postgres `CASE`, keyed alert dismissals per loan, and seeded realistic history through the services |
| Hardening & Polish | Mobile menu toggle, validation error format, locking & regression tests | Added mobile navbar `Burger` button, kept `update_item` edits inside its savepoint, locked `Item` rows on borrow/issue/archive, fixed chart bar heights, and blocked `pytest` from running against non-local DB hosts |
