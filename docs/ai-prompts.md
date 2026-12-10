# AI Prompts Log

Notes on the prompts I used while building and debugging the project.

## 1. Schema and timezone design
> "Help me design Postgres tables for an equipment lending app so only one loan can be requested or issued per item at once, loan events cannot be edited or deleted, and dismissed overdue alerts come back if the item is loaned out again and becomes overdue."
- Chose a partial unique index on open loans, `forbid_mutation()` database triggers on `loan_events`, `alert_dismissals` keyed by `loan_id`, and passing UTC `now` + local `today` (`Asia/Kolkata`) from Python instead of SQL `now()`.

## 2. Backend setup, login cookies, and transactions
> "Set up FastAPI auth with Argon2 password hashing, SHA-256 session cookies, CSRF header protection, login rate limiting, and pytest fixtures that roll back after each test."
- **What broke & fixed:**
  - `alembic upgrade head` failed with `KeyError: 'qualname'` because `alembic.ini` missed `qualname` under its logger config; also added `tzdata` for `ZoneInfo` on Windows.
  - Using `with db.begin():` inside route functions failed once `current_user` started a transaction via `autobegin`. Moved the transaction into `Depends(get_db, scope="function")` so commits finish before sending the HTTP response.

## 3. Loan rules, concurrency, and item edits
> "Write a transition table for requested -> issued -> returned, lost, and cancelled loans using conditional SQL updates, plus a multi-threaded test showing two people cannot request the same item at once."
- **What broke & fixed:**
  - Real committed threads in the concurrency test affected row counts for later tests, so I isolated that test in a temporary Postgres database.
  - Changing an item's code to a duplicate triggered a `500` in `update_item` because the code was changed before entering the `begin_nested()` savepoint. Moving the field changes inside the savepoint fixed it to return `409`.

## 4. React frontend and OpenAPI type generation
> "Set up React with Mantine, TanStack Query, and openapi-fetch so TypeScript types come straight from FastAPI's OpenAPI schema, and restrict member views so they only see active items and their own loans."
- **What broke & fixed:**
  - `dump_openapi.py` needed a lazy DB engine so CI can regenerate `openapi.json` without a running database.
  - Signing out from `/items` or `/alerts` kept the old redirect path in React Router state; updated sign-out to clear `state.from`.

## 5. Search, CSV tools, dashboard, and alerts
> "Add server-side filtering and sorting to /api/loans, UTF-8 CSV item import with per-row errors, bulk return using savepoints, formula-safe CSV export, dashboard metrics with an 8-week chart, overdue alerts, and a seed script with multi-week history."
- **What broke & fixed:**
  - Postgres rejected `CASE ... ELSE loans.status` in `dashboard.py` with `DatatypeMismatch` between `loan_status` enum and text; fixed by casting `Loan.status` to `Text`.
  - Jumping the test clock forward by 20 days expired the 7-day test session cookie, so the test re-authenticates after the jump.

## 6. Mobile menu and CSV quote edge cases
> "On a 375px phone screen the Mantine sidebar covers the whole page and hides Sign out, and an unclosed quote in CSV import swallows later rows. How should I fix both?"
- Added `useDisclosure` + a `Burger` toggle button for mobile navigation, validated CSV rows line by line with explicit column names in error messages, returned `{code, message}` on `422` validation errors, sorted bulk-return IDs before locking, scaled dashboard bars in a fixed-height container, and blocked `pytest` from running against non-local DB hosts.
