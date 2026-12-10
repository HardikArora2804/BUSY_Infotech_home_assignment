# Design Decisions

## 1. Backend and frontend stack
**Problem:** The app needs server-enforced business rules, CSV uploads/exports, and a React UI where TypeScript types stay aligned with backend endpoints.

**Solution:** Python 3.12 with sync FastAPI, SQLAlchemy 2.0, psycopg 3, and Alembic on the backend; React, Vite, Mantine, TanStack Query, and `openapi-fetch` on the frontend, with `openapi-typescript` generating types from `backend/openapi.json` and CI checking for drift.

**Reason:** FastAPI + Pydantic validates inputs at the API boundary and exports one OpenAPI schema that drives frontend types automatically. Sync SQLAlchemy makes PostgreSQL transactions, partial indexes, and triggers easier to read and debug than async ORM code or customizing Django admin for per-row bulk reports.

---

## 2. Single-origin hosting on Render and Neon Postgres
**Problem:** On a free-tier deployment, cookie sessions must work reliably across browsers and demo data should not disappear after 30 days.

**Solution:** Built the React app into static files served by FastAPI inside one Render Docker container, backed by Neon PostgreSQL in Singapore.

**Reason:** Hosting API and UI on separate domains forces cross-site cookies (`SameSite=None`), which strict browsers often block. One origin lets `HttpOnly; SameSite=Lax` cookies work without CORS config. Neon was chosen over Render's free Postgres (expires after 30 days) and Supabase free tier (pauses when idle).

---

## 3. Application clock and `DATE` due dates *(reversed from initial design)*
**Problem:** At first I used PostgreSQL `now()` defaults for timestamps and `timestamptz` for `due_at`. That broke down because Python tests could not control SQL `now()` to simulate overdue loans or multi-week history, and UTC timestamps caused off-by-one date bugs around local midnight.

**Solution:** Removed database timestamp defaults from business columns and injected a `Clock` passing UTC `now` and local `today` (`APP_TIMEZONE = Asia/Kolkata`) into every service. Changed `due_date` to a plain `DATE` (`overdue = status = 'issued' AND due_date < :today`).

**Reason:** Passing time from the app makes overdue checks, weekly dashboard counts, session expiration tests, and multi-week seeding repeatable and timezone-accurate.

---

## 4. One open loan per item and `Requested -> Cancelled`
**Problem:** Checking availability in Python alone creates a race condition where two concurrent requests can both succeed. Also, if a request cannot be cancelled, an unwanted request blocks that item indefinitely.

**Solution:** Added a partial unique index `one_open_loan_per_item` on `loans(item_id) WHERE status IN ('requested', 'issued')` (`409` on conflict), and added `requested -> cancelled` for the librarian or requesting member.

**Reason:** PostgreSQL guarantees uniqueness under concurrent requests even if two requests arrive at the same millisecond, and cancellation unblocks stale requests without building a full hold queue.

---

## 5. Item `missing_since` flag and `"Mark found"` recovery
**Problem:** If marking a loan `lost` just closes the loan row, the item no longer has an open loan and appears available in the catalogue even though the shelf is empty. Reopening the `lost` loan would alter immutable history.

**Solution:** Marking a loan `lost` sets `items.missing_since = :now` in the same transaction, showing `Missing` and blocking new loans. If the item turns up later, `"Mark found"` clears `missing_since` and appends a `found` event to that lost loan while keeping its status `lost`.

**Reason:** The catalogue accurately warns users that the item is missing while `loan_events` remains strictly append-only.

---

## 6. Member privacy on item history and conflict errors
**Problem:** Listing every borrower on an item page or inside conflict messages exposes other members' borrowing history.

**Solution:** Members see current item availability (`Available`, `Requested`, `Out`, `Overdue`, `Missing`) and only their own past loans on item pages. Conflict errors for members hide who has the item, and another member's loan or archived items return `404`. Librarians see full history and borrower names.

**Reason:** Everyone can see whether equipment is free without revealing who borrowed it.

---

## 7. Archive guard, row locking, and valid due dates
**Problem:** Archiving an item with an open loan strands that loan, a concurrent archive/lost action could race with issuing a request, and a past due date creates an overdue loan immediately.

**Solution:** Blocked archiving items with any `requested` or `issued` loan (`409`), locked the `Item` row (`SELECT ... FOR UPDATE`) before borrowing, issuing, or archiving, and rejected `due_date < today` (`422`). Direct issue allows any existing user account as borrower, labeled by role.

**Reason:** Row locking prevents status vs archive races, and rejecting past due dates prevents accidental day-zero overdue loans.

---

## 8. Savepoint bulk return and text-only CSV formula escaping
**Problem:** Inside a single transaction, one already-returned or missing loan in a bulk return cancels the valid returns too. On exports, spreadsheet apps can run formulas if text starts with `=`, `+`, `-`, `@`, `\t`, or `\r`, while blindly quoting everything mangles numeric columns like IDs.

**Solution:** Ran `POST /api/loans/bulk-return` with a nested savepoint (`db.begin_nested()`) per loan, sorting IDs ascending before locking while returning results in the original order. In `GET /api/loans/export.csv`, prefixed formula characters with `'` on text fields only.

**Reason:** Savepoints let valid returns commit together while reporting individual failures, sorted locks avoid deadlocks when two bulk returns overlap, and text-only escaping keeps numbers numeric.

---

## 9. Overdue alert dismissals stored per loan
**Problem:** Storing alert dismissal as a flag on `items` would hide future overdue alerts if the item is returned and loaned out again later.

**Solution:** Stored dismissals in `alert_dismissals(loan_id PK)` using `INSERT ... ON CONFLICT DO NOTHING`.

**Reason:** Because each dismissal belongs to a specific `loan_id`, a new overdue loan on the same item raises an alert automatically, and `ON CONFLICT DO NOTHING` prevents errors on duplicate clicks.
