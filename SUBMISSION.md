# Submission

- **GitHub repository:** `<pending: public URL under HardikArora2804>`
- **Live application URL:** `<pending: Render URL once deployed>`

## Demo Credentials

| Role | Name | Email | Password |
|---|---|---|---|
| Librarian | Kiran Deshmukh | `kiran.deshmukh@example.com` | `shelf-check-84` |
| Member | Sneha Pillai | `sneha.pillai@example.com` | `studio-loan-29` |

## Hosting & Cold-Start Note
- Hosted as a single Render Docker web service serving both `/api/*` and the built React SPA on the same origin, backed by Neon PostgreSQL 16.
- **Cold-start note:** Render's free tier spins down after ~15 minutes of inactivity and can take ~1 minute to wake on the first request; Neon wakes from scale-to-zero in a few hundred milliseconds.

## Goal Checklist (1–10)
- [x] 1. Accounts and roles
- [ ] 2. Catalogue items
- [ ] 3. Loans
- [ ] 4. Loan lifecycle with rules
- [ ] 5. Custodians
- [ ] 6. Finding loans
- [ ] 7. Bulk import, bulk return, CSV export
- [ ] 8. Dashboard
- [ ] 9. Immutable loan history
- [ ] 10. Overdue loan alerts
