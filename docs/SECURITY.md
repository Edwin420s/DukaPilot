# Security Architecture

## Implemented Controls

- **Password Hashing**: Argon2id (`argon2-cffi`) with safe memory/time parameters.
- **Cookie-Only Browser Authentication & CSRF Protection**:
  - Web clients authenticate exclusively via HTTP-only `SameSite=Lax` server-managed `UserSession` cookies (`credentials: "include"`) — zero tokens are persisted in browser `localStorage`.
  - Every state-changing cookie-authenticated request (`POST`, `PUT`, `PATCH`, `DELETE`) requires a server-bound double-submit `X-CSRF-Token` header matching both the `dukapilot_csrf` cookie and `UserSession.csrf_token` via constant-time comparison (`hmac.compare_digest`).
  - Non-browser API clients may use short-lived session-bound JWT Bearer tokens, which remain revocable via `UserSession.is_revoked` and expiry enforcement.
- **MFA & Account Protection**: Optional RFC 6238 TOTP authenticator app MFA, email verification tokens, password recovery tokens that revoke all existing sessions on reset, and account lockout throttling after repeated failed logins.
- **Fail-Closed Multi-Tenant Isolation**:
  - Backend permission guards verify active business membership on every route (`404` on unauthorized tenant IDs to prevent enumeration).
  - PostgreSQL Row-Level Security (`0002_postgres_rls.py`) applies **fail-closed** `USING` + `WITH CHECK` policies with `FORCE ROW LEVEL SECURITY` on all tenant tables and `journal_lines`. Missing or empty `app.current_business_id` denies all rows.
  - A SQLAlchemy `after_begin` session listener re-establishes transaction-local PostgreSQL tenant context automatically across commits.
  - Runtime API and Celery workers connect via a dedicated `NOSUPERUSER NOBYPASSRLS` role (`dukapilot_app`).
- **Payment & Billing Verification Trust**:
  - M-Pesa verification queries Safaricom Daraja OAuth + Transaction Status API and transitions records to `verification_pending` until a cryptographically signed Daraja callback confirms business, receipt, and exact amount match (rejecting amount mismatches with HTTP `409` and `mismatch_flagged` alerts).
  - Paid subscription plans never self-activate; checkout creates an unpaid invoice and activates only after a signed `X-Billing-Signature` payment webhook (or audited admin settlement confirmation) confirms exact payment.
- **RBAC Enforcement**: Backend permission matrix across `owner`, `manager`, `cashier`, `accountant`, `viewer`, and `platform_admin`.
- **Transport, CSP & Logging Hardening**: Strict `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, production HSTS, request correlation IDs (`X-Request-ID`), structured JSON logs with PII/secret redaction, and append-only `audit_events` + `security_events`.
