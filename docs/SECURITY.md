# Security Architecture

## Implemented Controls

- **Password Hashing**: Argon2id (`argon2-cffi`) with safe memory/time parameters.
- **Cookie-Only Browser Authentication & CSRF Protection**:
  - Web clients authenticate exclusively via HTTP-only `SameSite=Lax` server-managed `UserSession` cookies (`credentials: "include"`) — zero tokens are persisted in browser `localStorage`.
  - Every state-changing cookie-authenticated request (`POST`, `PUT`, `PATCH`, `DELETE`) requires a server-bound double-submit `X-CSRF-Token` header matching both the `dukapilot_csrf` cookie and `UserSession.csrf_token` via constant-time comparison (`hmac.compare_digest`).
  - Non-browser API clients may use short-lived session-bound JWT Bearer tokens, which remain revocable via `UserSession.is_revoked` and expiry enforcement.
- **MFA & Account Protection**: Optional RFC 6238 TOTP authenticator app MFA, email verification tokens, password recovery tokens that revoke all existing sessions on reset, and account lockout throttling after repeated failed logins.
- **Fail-Closed Multi-Tenant Isolation (Zero GUC Bypass)**:
  - Backend permission guards verify active business membership on every route (`404` on unauthorized tenant IDs to prevent enumeration).
  - PostgreSQL Row-Level Security (`0002_postgres_rls.py` + `0004_remove_rls_bypass_guc.py`) applies **strictly fail-closed** `USING` + `WITH CHECK` policies with `FORCE ROW LEVEL SECURITY` on all 27 tenant tables and `journal_lines`.
  - **No application-settable bypass GUC exists**: `app.bypass_rls` is completely absent from all policies. Even if a compromised `dukapilot_app` session runs `SET LOCAL app.bypass_rls = 'true'`, PostgreSQL still returns `0` rows unless `app.current_business_id` matches the row's `business_id`.
  - **Three separated database roles** (`infrastructure/postgres/init-roles.sql`):
    1. `dukapilot` (`MIGRATION_DATABASE_URL`): schema owner, used solely for Alembic migrations.
    2. `dukapilot_app` (`DATABASE_URL`): `NOSUPERUSER NOBYPASSRLS`, used by all tenant-scoped API requests.
    3. `dukapilot_system` (`SYSTEM_DATABASE_URL`): `NOSUPERUSER BYPASSRLS`, used exclusively by trusted internal background workers (`outbox_service`, Celery scheduled tasks) and platform admin summaries.
  - **Narrow `SECURITY DEFINER` webhook lookups**: Unauthenticated provider callbacks resolve only a single `business_id` via tightly scoped, read-only SQL functions (`dukapilot_resolve_billing_invoice_business` and `dukapilot_resolve_mpesa_conversation_business` with pinned `search_path = public, pg_temp`), then bind strict `app.current_business_id` tenant context before touching any tenant row.
  - A SQLAlchemy `after_begin` session listener automatically re-establishes transaction-local PostgreSQL tenant context across commits.
- **Honest M-Pesa & Billing Callback Trust Model**:
  - Safaricom Daraja does **not** natively sign custom HMAC headers on `ResultURL` callbacks. DukaPilot therefore exposes two explicit, honestly documented callback paths:
    1. **Native Safaricom Daraja Callback (`POST /api/v1/mpesa/daraja/callback`)**: Authenticated via a private high-entropy `MPESA_CALLBACK_TOKEN` query/header secret, optional `MPESA_ALLOWED_CALLBACK_IPS` Safaricom egress allowlist, and strict correlation against the Daraja `ConversationID` / `OriginatorConversationID` issued during DukaPilot's outbound `TransactionStatusQuery`, plus exact M-Pesa receipt and minor-unit amount matching.
    2. **Trusted Signing Gateway Webhook (`POST /api/v1/mpesa/webhook`)**: For deployments behind a verified reverse proxy / signing gateway (e.g., API Gateway, Cloudflare Worker, or Safaricom TLS-terminating relay) that validates provider TLS/IP and signs payloads with HMAC-SHA256 (`X-Mpesa-Signature`), enforced alongside optional `X-Mpesa-Timestamp` replay-window rejection (`MPESA_WEBHOOK_MAX_AGE_SECONDS`), optional `MPESA_ALLOWED_CALLBACK_IPS`, and `ConversationID` + exact amount validation.
  - Clicking "Verify" queries Safaricom Daraja OAuth + Transaction Status Query and moves the record to `verification_pending` — never directly to `provider_verified`. Amount, receipt, or `ConversationID` mismatches are rejected with HTTP `409`, marked `mismatch_flagged`, and emit a merchant alert + `SecurityEvent`.
  - Paid subscription plans never self-activate; checkout creates an unpaid invoice (`awaiting_payment` or `pending_payment`) and activates only after a verified payment callback (or audited admin settlement confirmation) confirms exact invoice amount.
- **RBAC Enforcement**: Backend permission matrix across `owner`, `manager`, `cashier`, `accountant`, `viewer`, and `platform_admin`.
- **Transport, CSP & Logging Hardening**: Strict `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, production HSTS, request correlation IDs (`X-Request-ID`), structured JSON logs with PII/secret redaction, and append-only `audit_events` + `security_events`.
