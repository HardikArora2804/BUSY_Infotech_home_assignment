# Day 3 Review (`day3-start..537ff21`)

Reviewed all Day 3 commits (`c11a37a..537ff21`) against **Goals 6, 7, 8, and 10** (`brief.md`), Part B (`B1`–`B7`), and `AGENTS.md`.

## Findings

1. **PostgreSQL `DatatypeMismatch` in `dashboard.py` `CASE` expression** — *Caught & Fixed in Block 3.4*
   - **Evidence:** `backend/app/services/dashboard.py` (`_effective_status_expr`), `backend/tests/test_dashboard.py`.
   - **Details:** Grouping loans by effective status initially wrote `case(..., else_=Loan.status)` without casting the `loan_status` enum column to `Text`, causing Postgres to reject mixing `loan_status` and `VARCHAR`.
   - **Verdict:** Fixed immediately with `else_=cast(Loan.status, Text)` before committing `b983d90`.

2. **Clock-jump session expiration during multi-week test** — *Caught & Verified in Block 3.4*
   - **Evidence:** `backend/tests/test_dashboard.py`, `backend/app/auth/sessions.py`.
   - **Details:** Advancing `FixedClock` from Nov 16 to Dec 6 (20 days) exceeded the 7-day session TTL (`SESSION_TTL_DAYS`), returning `401` until the test librarian logged back in.
   - **Verdict:** Confirmed that session expiration follows the injected `Clock` deterministically; added re-login after the 20-day jump.

3. **Loan list item picker capped at 100 items** — *Minor (Accepted / Documented)*
   - **Evidence:** `frontend/src/pages/LoansPage.tsx` (`itemsPickerQuery` with `page_size: 100`).
   - **Details:** The dropdown loads the first 100 items while server-side text search (`q=`) searches across the entire `items` table regardless of size.
   - **Verdict:** Accepted for current scale; noted under scalability trade-offs in `docs/schema.md`.

4. **Database owner used for runtime queries (`app_rw` role deferred)** — *Minor (Documented)*
   - **Evidence:** `docs/schema.md`, `backend/migrations/versions/0003_loans_events.py`.
   - **Details:** `loan_events` is guarded by the `forbid_mutation()` database trigger against application writes, while creating a separate non-owner `app_rw` database role was skipped under the 12-hour cap.
   - **Verdict:** Documented honestly in `docs/schema.md` and `docs/plan.md`.
