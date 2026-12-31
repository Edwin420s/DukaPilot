# Security Architecture

## Implemented Controls

- **Password Hashing**: Argon2id (`argon2-cffi`) with safe memory/time parameters.
- **Cookie-Only Browser Authentication & CSRF Protection**:
  - Web clients authenticate exclusively via HTTP-only `SameSite=Lax` server-managed `UserSession` cookies (`credentials: "include"`) — zero tokens are persisted in browser `localStorage`.
  - Every state-changing cookie-authenticated request (`POST`, `PUT`, `PATCH`, `DELETE`) requires a server-bound double-submit `X-CSRF-Token` header matching both the `dukapilot_csrf` cookie and `UserSession.csrf_token` via constant-time comparison (`hmac.compare_digest`).
  - Non-browser API clients may use short-lived session-bound JWT Bearer tokens, which remain revocable via `UserSession.is_revoked` and expiry enforcement.
- **MFA & Account Protection**: Optional RFC 6238 TOTP authenticator app MFA, email verification tokens, password recovery tokens that revoke all existing sessions on reset, and account lockout throttling after repeated failed logins.
- **Fail-Closed Multi-Tenant Isolation & Structural Process Separation**:
  - Backend permission guards verify active business membership on every route (`404` on unauthorized tenant IDs to prevent enumeration).
  - PostgreSQL Row-Level Security (`0002_postgres_rls.py` + `0004_remove_rls_bypass_guc.py`) applies **strictly fail-closed** `USING` + `WITH CHECK` policies with `FORCE ROW LEVEL SECURITY` on all 27 tenant tables and `journal_lines`.
  - **No application-settable bypass GUC exists**: `app.bypass_rls` is completely absent from all policies. Even if a compromised `dukapilot_app` session runs `SET LOCAL app.bypass_rls = 'true'`, PostgreSQL still returns `0` rows unless `app.current_business_id` matches the row's `business_id`.
  - **Structural process isolation across three PostgreSQL roles** (`infrastructure/postgres/init-roles.sql`, `docker-compose.yml`, `docker-compose.prod.yml`):
    1. **Migration Job (`PROCESS_ROLE=migration`, `dukapilot`)**: One-shot init container only; never runs HTTP or worker traffic.
    2. **HTTP API Process (`PROCESS_ROLE=api`, `dukapilot_app` — `NOSUPERUSER NOBYPASSRLS`)**: Receives **ONLY `DATABASE_URL`**. Neither `SYSTEM_DATABASE_URL` nor `MIGRATION_DATABASE_URL` is provided to the API container, and `app/core/database.py` does not construct or expose any privileged engine. Production startup fails fast if `SYSTEM_DATABASE_URL` is ever injected into `PROCESS_ROLE=api` or if `DATABASE_URL` uses a privileged username or placeholder password.
    3. **Isolated Background Worker (`PROCESS_ROLE=worker`, `dukapilot_system` — `NOSUPERUSER BYPASSRLS`)**: The ONLY runtime process granted `SYSTEM_DATABASE_URL` via isolated `app/workers/system_db.py` (never imported by API routes) for outbox dispatch and scheduled insight refreshes.
  - **Narrow `SECURITY DEFINER` database functions** (`0004_rls_security_definer`, `0005_isolate_privileged_db`, pinned `SET search_path = public, pg_temp`, granted exclusively to `dukapilot_app`):
    - `dukapilot_resolve_billing_invoice_business(VARCHAR)` and `dukapilot_resolve_billing_invoice_business_by_id(VARCHAR)` — return ONLY `business_id` for a single invoice.
    - `dukapilot_resolve_mpesa_conversation_business(VARCHAR)` — returns ONLY `business_id` for a single Daraja `ConversationID`.
    - `dukapilot_platform_admin_metrics()` — returns strictly operational aggregate counts (zero ledger lines, zero account balances, zero customer PII) for Platform Administration.
  - A SQLAlchemy `after_begin` session listener automatically re-establishes transaction-local PostgreSQL tenant context across commits.
- **Honest M-Pesa & Billing Callback Trust Model**:
  - Safaricom Daraja does **not** natively sign custom HMAC headers on `ResultURL` callbacks. DukaPilot therefore exposes two explicit callback paths:
    1. **Native Safaricom Daraja Callback (`POST /api/v1/mpesa/daraja/callback`)**: Authenticated via `Authorization: Bearer <MPESA_CALLBACK_TOKEN>` or `X-Callback-Token` header (preferred behind TLS relay) or private query `?token=` for direct Daraja delivery, plus optional `MPESA_ALLOWED_CALLBACK_IPS` egress allowlist and strict correlation against Daraja `ConversationID` / `OriginatorConversationID`, receipt, and exact minor-unit amount. Structured log redaction strips `token=` query secrets and `X-Callback-Token` headers, and production deployments must scrub query strings from reverse-proxy access logs on this path.
    2. **Trusted Signing Gateway Webhook (`POST /api/v1/mpesa/webhook`)**: For deployments behind a verified reverse proxy / signing gateway that validates provider TLS/IP and signs payloads with HMAC-SHA256 (`X-Mpesa-Signature`), enforced alongside `X-Mpesa-Timestamp` replay-window rejection (`MPESA_WEBHOOK_MAX_AGE_SECONDS`), optional `MPESA_ALLOWED_CALLBACK_IPS`, and `ConversationID` + exact amount validation.
  - **Exact Financial Amount Integrity**: M-Pesa STK Push rejects sub-shilling or fractional-cent amounts (`amount_minor < 100` or `amount_minor % 100 != 0`) with HTTP `422` rather than silently rounding, ensuring every provider charge reconciles to the exact ledger amount.
  - Clicking "Verify" queries Safaricom Daraja OAuth + Transaction Status Query and moves the record to `verification_pending` — never directly to `provider_verified`. Amount, receipt, or `ConversationID` mismatches are rejected with HTTP `409`, marked `mismatch_flagged`, and emit a merchant alert + `SecurityEvent`.
  - Paid subscription plans never self-activate; checkout creates an unpaid invoice and activates only after a verified payment callback (or audited admin settlement confirmation) confirms exact invoice amount.
- **RBAC Enforcement**: Backend permission matrix across `owner`, `manager`, `cashier`, `accountant`, `viewer`, and `platform_admin`.
- **Transport, CSP & Logging Hardening**: Strict `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, production HSTS, request correlation IDs (`X-Request-ID`), structured JSON logs with PII/secret/URL-token redaction, and append-only `audit_events` + `security_events`.
