# Security Architecture

## Implemented Controls

- **Password Hashing**: Argon2id (`argon2-cffi`) with safe memory/time parameters.
- **Session & Token Auth**: Server-managed revocable `UserSession` records delivered via HTTP-only SameSite cookies + short-lived signed JWT bearer tokens.
- **MFA & Account Protection**: Optional RFC 6238 TOTP authenticator app MFA, email verification tokens, password recovery tokens that revoke all existing sessions on reset, and account lockout throttling after repeated failed logins.
- **Multi-Tenant Isolation**: Backend permission guards verify active business membership on every route (`404` on unauthorized tenant IDs to prevent tenant enumeration) + PostgreSQL Row-Level Security migration (`0002_postgres_rls.py`).
- **RBAC Enforcement**: Backend permission matrix across `owner`, `manager`, `cashier`, `accountant`, `viewer`, and `platform_admin`.
- **Financial & Sync Integrity**: `Idempotency-Key` replay protection, immutable journal entries with audited reversals, HMAC-SHA256 webhook signature verification for M-Pesa callbacks, and expiring signed URLs for receipt downloads.
- **Transport & Logging Hardening**: Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`), request correlation IDs (`X-Request-ID`), structured JSON logs with PII/secret redaction, and append-only `audit_events` + `security_events`.
