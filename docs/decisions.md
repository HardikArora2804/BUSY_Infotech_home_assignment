# Design Decisions

## 1. Stack: FastAPI (sync) + SQLAlchemy 2.0 + React/Mantine + TypeScript
- **Chose:** Python 3.12 + FastAPI (`sync def` handlers), SQLAlchemy 2.0, psycopg 3, Alembic, Pydantic v2 on the backend; React + Vite + Mantine + TanStack Query + `openapi-fetch` (`openapi-typescript`) on the frontend.
- **Rejected:** Django admin/templates (too rigid for custom per-row bulk reports and rule-driven action payloads) or learning a brand-new stack.
- **Why:** FastAPI + Pydantic v2 gives typed validation and an OpenAPI schema from which TypeScript client types are generated automatically; sync SQLAlchemy with raw SQL migrations keeps partial unique indexes and triggers explicit and easy to explain.

## 2. Hosting: Neon Postgres + Single Render Docker Web Service
- **Chose:** Neon free Postgres + one Render Docker web service serving both `/api/*` and the built React SPA on the same origin.
- **Rejected:** Render Postgres free (expires after 30 days), Supabase free (pauses after ~7 days of inactivity), and split Vercel + Render origins (turns session cookies cross-site unless proxied).
- **Why:** Reviewers may open the submission weeks later; Neon wakes from scale-to-zero in milliseconds without expiring in 30 days, and same-origin serving avoids CORS and cross-site cookie blocking (`SameSite=Lax`).

## 3. Time as a Parameter (Later Reversed from v1)
- **Initial v1 choice:** Use SQL `now()` / column defaults for timestamps and store `due_at` as `timestamptz`.
- **Later reversed because:** An adversarial design review showed SQL `now()` cannot be controlled by an injected Python test clock (breaking deterministic overdue/alert tests and realistic historical seeding), and UTC `timestamptz` due dates cause off-by-one overdue and weekly boundary bugs across timezones.
- **Final v2 choice:** Inject a `Clock` (`now` in UTC, `today_local` in `APP_TIMEZONE`), bind `:now` and `:today` explicitly in queries, omit DB defaults on business timestamps, and store `due_date` as `date` (`overdue = status='issued' AND due_date < :today`).

## 4. At Most One Open Loan per Item & `Requested → Cancelled`
- **Brief quote:** *"While a catalogue item has any open loan against it — Requested or Issued, including one that has become overdue — the server refuses to issue that item on a different loan. Any other move must be rejected by the server with a message explaining why."* (`brief.md`, Goal 4)
- **Ambiguity:** Allowing two simultaneous `Requested` loans creates a deadlock where neither can be issued, and the brief defines no way for an unwanted `Requested` loan to clear.
- **Chose:** Enforce at most one open loan (`status IN ('requested', 'issued')`) per item via partial unique index `one_open_loan_per_item` (rejecting concurrent/duplicate requests with `409`), and add `requested → cancelled` (allowed by a librarian or the requesting member).
- **Rejected:** Multiple concurrent requests or a hold queue (listed as an optional stretch goal in the brief).

## 5. Lost Loan Marks Item `Missing` + `"Mark found"` Recovery
- **Brief quote:** *"An item goes missing and the sheet still shows it as available, so the next person who wants it finds an empty shelf and no explanation."* (`brief.md`, scenario) and *"Nothing in this timeline can be edited or deleted after the fact"* (`brief.md`, Goal 9).
- **Chose:** Marking a loan `lost` atomically sets `items.missing_since = :now` in the same transaction, blocking new requests/issues and showing `Missing` in the catalogue. If the item turns up later, a librarian's `"Mark found"` clears `missing_since` and appends a `found` event to that lost loan's timeline without changing the loan's `lost` status.
- **Rejected:** Reopening a `lost` loan or leaving the item `Available` immediately after marking a loan lost.

## 6. Member Privacy on Item History & Conflict Messages
- **Brief quote:** *"Members can request an item and see their own loans"* (Goal 1) vs *"Opening an item shows every loan ever made against it"* (Goal 3).
- **Chose:** Resolved the tension in favour of borrower privacy: members see live item availability (`Available` / `Requested` / `Out` / `Overdue` / `Missing`) and only their own loans on `GET /api/items/{id}`, `404` on another member's loan or archived items, and conflict errors without another member's name. Librarians see full loan history and borrower names.
- **Rejected:** Exposing every member's borrowing history to all members.

## 7. Archiving Refuses Open Loans & `due_date >= today`
- **Chose:** Refuse archiving any item that has an open loan (`requested` or `issued`, returning `409`), and require `due_date >= today` when issuing or direct-issuing a loan (`422`).
- **Why:** Prevents archiving an item out from under an active/pending loan and prevents creating an already-overdue loan on day zero. (Borrowers on direct issue can be any existing user, labeled with role in the UI.)

## 8. Savepoint-Isolated Bulk Return & Formula-Safe Text CSV Export
- **Brief quote:** *"report per loan what succeeded and what was rejected, such as a loan that was already returned. Separately, export every item currently out on loan, with its borrower and due date, as a CSV file."* (`brief.md`, Goal 7)
- **Chose:** Run `POST /api/loans/bulk-return` inside one outer transaction with `db.begin_nested()` savepoints per deduplicated `loan_id` (capped at 200), and sanitize spreadsheet formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) with a leading `'` strictly on text columns in `GET /api/loans/export.csv` (keeping `loan_id` numeric).
- **Rejected:** Rolling back the whole batch on one invalid ID, issuing 200 separate transactions, or wrapping numeric IDs/numbers in quotes/apostrophes.

## 9. Per-Loan Alert Dismissals (`alert_dismissals` Keyed by `loan_id`)
- **Brief quote:** *"A librarian can dismiss the alert for that loan. If the item is later issued again and becomes overdue on the new loan, the alert returns."* (`brief.md`, Goal 10)
- **Chose:** Store dismissals in `alert_dismissals(loan_id PK)` with `ON CONFLICT DO NOTHING` rather than an `items.alert_dismissed_at` flag or mutating `loans`.
- **Why:** Keying by `loan_id` makes re-alerting automatic on any future loan for the same item, and `ON CONFLICT DO NOTHING` prevents double-click `500` errors without needing extra lock rows.
