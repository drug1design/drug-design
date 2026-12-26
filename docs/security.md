# Security Notes

- CORS is controlled by CORS_ORIGINS.
- Input payloads are Pydantic/FastAPI validated.
- FASTA and batch requests must be bounded.
- Secrets must be environment variables or a secret manager.
- Accounts store an email, a password hash and session token hashes only; no user work is saved. See `docs/workspace.md`.
- Before production: add authentication, API keys, rate limiting, CSP/HSTS, dependency scanning, audit logs and backups.
