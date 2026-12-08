# Design Plan v1 Summary (Pre-Review)

Initial architectural approach before adversarial review:
- **Time & overdue:** Derive overdue and timestamps using PostgreSQL `now()`; tests would use an injected Python clock.
- **Due dates:** Store `due_at` as `timestamptz` populated from a date picker.
- **Visibility & dashboard:** Item page shows all loans to everyone; conflict messages name the borrower; dashboard is librarian-only and custodian breakdown counts open loans only.
- **Lost items:** Mark loan `lost`, without a separate item-level missing flag or catalogue availability badge.
- **Concurrency & immutability:** Hold back the partial unique index until later to "discover" the race; rely on DB grants for append-only history; run migrations in the Docker container `CMD`.
- **Testing & CI:** Tests share a single database; CI checks TypeScript build without regenerating OpenAPI types.
- **Schedule:** 6 × 2h sessions with zero buffer and no dedicated pre-commit CSRF/pooling hardening.
