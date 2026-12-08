# Day 1 Review (`day1-start..HEAD`)

Reviewed Day 1 commits against **Goal 1** (`brief.md` lines 28–32), Part B (`B1`, `B5`, `B6`, `B7`), `AGENTS.md`, and live Render verification (`https://busy-infotech-asset-lending.onrender.com`).

## Findings

1. **Signing out from a sub-route leaked `state.from` to the next user** — *Minor (Accepted & Fixed)*
   - **Evidence:** `frontend/src/components/AppLayout.tsx`, `frontend/src/auth/RequireAuth.tsx`, `frontend/src/pages/LoginPage.tsx` (observed during live Render check: Member signing in after Librarian signed out from `/items` was redirected to `/items` instead of `/`).
   - **Why it matters:** Clearing `["me"]` before navigating caused `<RequireAuth>` to redirect with `state: { from: previousPath }`; signing out from `/alerts` would route a subsequent member into a restricted page.
   - **Fix:** Navigated to `/login` with `state: { signedOut: true }` before triggering `logout.mutate()`, and skipped auto-redirect on `LoginPage` when `signedOut` is set. Fixed in commit `e7cf964`.

2. **`get_db()` opens a transaction on read-only `GET` requests** — *Minor (Rejected — Intentional Trade-off)*
   - **Evidence:** `backend/app/db.py` (`with Session(...) as session, session.begin():`).
   - **Why it matters:** Read-only endpoints (`/api/auth/me`, `/api/healthz`) incur a no-op `BEGIN/COMMIT`.
   - **Verdict:** Kept intentionally. Calling `current_user` on authenticated `POST` routes runs a `SELECT` that triggers SQLAlchemy 2.0 `autobegin`; wrapping the entire request lifecycle in `get_db()` guarantees one atomic unit of work without risking `InvalidRequestError` or uncommitted savepoints.

3. **`logout` cookie deletion omits `httponly` / `samesite` / `secure` flags** — *Minor (Accepted / Low Risk)*
   - **Evidence:** `backend/app/api/auth.py` (`response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")`).
   - **Verdict:** Modern browsers clear cookies by name + path, and the DB session row is deleted server-side so the token is immediately invalid even if retained. Deferred unless cookie issues appear in Safari/mobile testing.

4. **`X-Forwarded-For` rightmost hop in `get_client_ip`** — *Minor (Accepted / Documented)*
   - **Evidence:** `backend/app/auth/rate_limit.py`.
   - **Verdict:** Reading the proxy-appended rightmost IP in `ENV=prod` prevents client header spoofing on Render while separating users behind Render's proxy. Rate limiter remains best-effort per instance (Part B5).
