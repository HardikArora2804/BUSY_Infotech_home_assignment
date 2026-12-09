# Day 2 Review (`day2-start..HEAD`)

Reviewed all 7 Day 2 commits (`c5891ee..0aff0ed`) against **Goals 2, 3, 4, 5, and 9** (`brief.md`), Part B (`B2`, `B3`, `B7`), and `AGENTS.md`.

## Findings

1. **Member loan visibility on `GET /api/items/{id}`** — *Minor (Accepted / Documented)*
   - **Evidence:** `backend/app/services/items.py` (`get_item`), `brief.md` lines 29–31 vs 40–41.
   - **Details:** `GET /api/items/{id}` scopes `loans` to `borrower_id == actor.id` for members instead of showing every borrower's loan on that item.
   - **Verdict:** Intentional privacy choice matching `B2` and `AGENTS.md` (*"never reveal another member's identity to a member"*). Documented in `docs/decisions.md` (Decision 6).

2. **Direct issue allows any existing user (librarian or member) as `borrower_id`** — *Minor (Accepted / Documented)*
   - **Evidence:** `backend/app/services/loans.py` (`create_direct_loan`) & `frontend/src/components/ItemModals.tsx` (`DirectLoanModal`).
   - **Details:** Checks that `borrower_id` exists (`422` otherwise) without restricting `role == 'member'`.
   - **Verdict:** Accepted; librarians may also borrow shared equipment, and the picker labels each user's role.

3. **Edge validation tests for `due_date < today` and missing direct-issue fields** — *Minor (Accepted for Day 3 polish)*
   - **Evidence:** `backend/app/services/loans.py` (`_check_due_date`), `backend/app/api/loans.py`, `backend/tests/test_loans.py`.
   - **Details:** Both `422` checks are implemented and live-enforced, and `POST /api/items/{id}/found` without a JSON body was verified against `TestClient`, though `test_loans.py` does not yet have dedicated assertions for past `due_date` or missing `borrower_id`.

4. **Catalogue availability via `LEFT OUTER JOIN` vs denormalized `items.current_loan_id`** — *Minor (Rejected — Intentional)*
   - **Evidence:** `backend/app/services/items.py` (`availability_expr`).
   - **Verdict:** Rejected denormalization; joining the unique open loan (`status IN ('requested', 'issued')`) keeps `loans` as the single source of truth without risking pointer drift.
