# Database Schema

The database uses PostgreSQL 16 across four Alembic migrations (`0001_users_sessions` to `0004_alert_dismissals`).

## Tables

### `users`
- `id` (`BIGINT` primary key)
- `email` (`CITEXT`, unique, case-insensitive) with a text-search index
- `name` (`TEXT`) with a text-search index
- `password_hash` (`TEXT`, Argon2)
- `role` (`user_role` enum: `'librarian'` or `'member'`)
- `created_at` (`TIMESTAMPTZ`, passed from Python `Clock`, no DB default)

### `sessions`
- `id` (`BIGINT` primary key)
- `token_hash` (`TEXT`, unique SHA-256 hash of the cookie token)
- `user_id` (`BIGINT`, references `users.id` with cascade delete)
- `created_at` (`TIMESTAMPTZ`), `expires_at` (`TIMESTAMPTZ`, indexed)

### `items`
- `id` (`BIGINT` primary key)
- `code` (`TEXT`, unique, trimmed and uppercased, non-empty check)
- `title` (`TEXT`, non-empty check, text-search index)
- `category` (`TEXT`, non-empty check, indexed)
- `archived_at` (`TIMESTAMPTZ`, nullable; hides old items from default member view without deleting loan history)
- `missing_since` (`TIMESTAMPTZ`, nullable; set when a loan is marked lost, cleared when found)
- `created_at`, `updated_at` (`TIMESTAMPTZ`)

### `item_custodians`
- `item_id` (`BIGINT`, references `items.id` with cascade delete)
- `librarian_id` (`BIGINT`, references `users.id`, indexed)
- `assigned_at` (`TIMESTAMPTZ`)
- Primary key on `(item_id, librarian_id)`

### `loans`
- `id` (`BIGINT` primary key)
- `item_id` (`BIGINT`, references `items.id`)
- `borrower_id` (`BIGINT`, references `users.id`, indexed)
- `status` (`loan_status` enum: `'requested'`, `'issued'`, `'returned'`, `'lost'`, `'cancelled'`)
- `requested_at` (`TIMESTAMPTZ`, indexed, no DB default)
- `issued_at` (`TIMESTAMPTZ`, nullable)
- `due_date` (`DATE`, nullable; evaluated in `APP_TIMEZONE` so overdue means `status = 'issued' AND due_date < :today`)
- `closed_at` (`TIMESTAMPTZ`, nullable)
- **Checks and indexes:**
  - `issued_fields`: non-requested/non-cancelled loans must have `issued_at` and `due_date`.
  - `closed_fields`: closed loans (`returned`, `lost`, `cancelled`) must have `closed_at`.
  - Partial unique index `one_open_loan_per_item`: allows only one row per `item_id` where `status IN ('requested', 'issued')`.
  - Index on `(status, due_date)` for overdue and active-loan queries.

### `loan_events`
- `id` (`BIGINT` primary key)
- `loan_id` (`BIGINT`, references `loans.id`)
- `type` (`loan_event_type` enum: `'requested'`, `'issued'`, `'returned'`, `'lost'`, `'cancelled'`, `'found'`, `'note'`)
- `actor_id` (`BIGINT`, references `users.id`)
- `note` (`TEXT`, nullable)
- `occurred_at` (`TIMESTAMPTZ`, indexed with `loan_id`, no DB default)
- **Immutability triggers:** `forbid_mutation()` runs `BEFORE UPDATE OR DELETE` and `BEFORE TRUNCATE`, raising an error if anything tries to change or delete history rows.

### `alert_dismissals`
- `loan_id` (`BIGINT` primary key, references `loans.id`)
- `dismissed_by` (`BIGINT`, references `users.id`)
- `dismissed_at` (`TIMESTAMPTZ`, no DB default)

## Relationships
- One user has many sessions and many borrowed loans.
- One item has many loans (at most one active `requested` or `issued` loan at a time).
- One loan has many events and zero or one alert dismissal.
- Items and librarian custodians have a many-to-many link through `item_custodians`.

## Database vs Application Rules

| Rule | Where checked | Why |
|---|---|---|
| Only one open loan per item | Database (`one_open_loan_per_item` index) | Stops simultaneous requests from both succeeding |
| Unique item `code` and user `email` | Database (`UNIQUE` + `citext`) | Concurrent inserts cannot create duplicates |
| Required dates per loan status | Database (`CHECK` constraints) | Prevents partial or invalid rows in the DB |
| Immutable `loan_events` | Database (`forbid_mutation` trigger) | Blocks edits and deletes at the storage layer |
| Allowed transitions and clear messages | App + Database (`loan_rules.py` + conditional `UPDATE`) | App explains why a move failed; conditional update guarantees atomic writes |
| Custodians must be librarians | Application (`422`) | Cross-table role check without complex triggers |
| Duplicate alert dismiss ignored | App + Database (`alert_dismissals` PK + `ON CONFLICT DO NOTHING`) | Double-clicking dismiss returns success instead of `500` |
| Member privacy and scoping | Application | Members only see active items and their own loans |

## Deliberate Denormalisation
None. Loan status lives on `loans.status` and updates in the same transaction as `loan_events` instead of replaying every event on every read. I avoided storing a `current_loan_id` column on `items` because joining `loans` directly prevents the two tables from getting out of sync.

## What Breaks First at 100× Data
1. **Loan text search (`GET /api/loans`):** Searching across item title, item code, borrower name, and borrower email with `OR` prevents Postgres from using a single index well. Adding a maintained search vector (`tsvector`) would speed this up.
2. **Exact `COUNT(*)` and high page numbers:** `OFFSET` pagination scans and skips earlier rows on later pages. Keyset/cursor pagination and cached counts would handle large tables better.
3. **Dashboard totals:** Grouping across all loans and custodians on every `/` page load will get slower with hundreds of thousands of loans unless backed by summary caching or narrower partial indexes.
4. **Growing `loan_events` and expired `sessions`:** Keeping all event history forever grows the events table over time, and expired session rows accumulate unless pruned periodically.
