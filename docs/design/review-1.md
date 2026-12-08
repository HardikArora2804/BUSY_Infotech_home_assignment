# Design Review 1 (v1 → v2 Findings)

Adversarial review of v1 against the assignment brief identified these gaps before writing code:

1. **SQL `now()` vs testable clock:** A Python test clock cannot override SQL `now()` inside Postgres, breaking overdue/alert tests and making all seeded history land "today". **Fix:** Pass `now` from an injected Python clock and bind `:now` / `:today` in queries; omit DB defaults on business timestamps.
2. **`due_at timestamptz` off-by-one:** Using UTC `timestamptz` can mark a loan overdue on its own due day and compute "this week" in UTC instead of local time. **Fix:** Store `due_date` as `date` and compute `today` and Monday week boundaries in `APP_TIMEZONE`.
3. **Member data leaks:** Showing every loan on an item page and naming borrowers in conflict errors violates "members see their own loans". **Fix:** Introduce a strict visibility matrix (members never see other borrowers' loans or identities).
4. **Missing item shelf bug:** Marking a loan `lost` closes the loan, making the item appear available again. **Fix:** Add `items.missing_since` plus computed catalogue availability (`Missing` / `Out` / `Overdue` / `Requested` / `Available`).
5. **Staged race & flaky thread test:** Holding back the partial unique index to "discover" it later is artificial, and uncoordinated threads are flaky. **Fix:** Ship `one_open_loan_per_item` in migration `0003` and prove it with a deterministic lock-blocking test.
6. **`issued` filter vs dashboard mismatch:** Excluding overdue from `status=issued` disagrees with dashboard "items currently out". **Fix:** `issued` includes overdue everywhere; `overdue` is a narrower filter.
7. **Shared test DB pollution:** Cross-test state corrupts counts and pagination totals. **Fix:** Rollback-per-test savepoint harness (only the concurrency test commits).
8. **Type drift in CI:** Generated `schema.d.ts` can go stale silently. **Fix:** CI dumps `app.openapi()`, regenerates `schema.d.ts`, and fails on diff.
9. **Immutability & migrations in `CMD`:** Grants alone weren't provisioned and running migrations at container boot slows cold starts with owner credentials. **Fix:** Enforce immutability via trigger (`forbid_mutation`), run migrations locally before push, and treat an `app_rw` DB role as Day 3 hardening.
10. **Serverless DB idle drops & schedule risk:** Neon scales to zero and drops idle pooled connections; Day 2 had zero buffer. **Fix:** Configure `pool_pre_ping=True, pool_recycle=240` in same region as Render, and rebalance Day 2/Day 3 with daily review buffers.
11. **Dashboard visibility & edge cases:** Members need aggregate headline counts ("anyone should be able to tell what is currently out"); custodian breakdown needs all statuses + `Unassigned`; added CSRF header (`X-Requested-With`), `.dockerignore`, idempotent alert dismiss, `NULLS LAST` + `, id` tiebreaker, and text-only CSV formula escaping.
