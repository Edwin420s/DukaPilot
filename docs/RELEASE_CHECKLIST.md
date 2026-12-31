# Release Readiness Checklist

This checklist separates **Implemented**, **Automated-Tested / CI-Verified**, **Externally Verified (Staging)**, and **Production-Deployed** gates. A commercial release requires all P0 gates checked off with linked evidence.

## Stage 1 — Code & Automated Verification (CI)

- [x] Fail-closed PostgreSQL RLS across all 27 tenant tables + `journal_lines` with `FORCE ROW LEVEL SECURITY` and zero `app.bypass_rls` GUC (`0002_postgres_rls.py`, `0004_remove_rls_bypass_guc.py`, `0005_isolate_privileged_db.py`).
- [x] Structural API/Worker privilege isolation: `backend` API container receives ONLY `dukapilot_app` (`NOBYPASSRLS`) with zero `SYSTEM_DATABASE_URL` or `MIGRATION_DATABASE_URL`, isolated `migrate` init container, isolated `worker` container with `app/workers/system_db.py`, strict `docker-compose.prod.yml` with zero fallback passwords, and production startup guards.
- [x] Live PostgreSQL 16 CI test under `dukapilot_app` (`NOSUPERUSER NOBYPASSRLS`) proving cross-tenant read/write/update/delete denial, `SET LOCAL app.bypass_rls = 'true'` denial, narrow `SECURITY DEFINER` function scoping, AND live PostgreSQL concurrent cashier stock-oversell prevention.
- [x] Cookie-only browser authentication (`HTTP-only SameSite=Lax`) with server-bound `X-CSRF-Token` validation and zero `localStorage` token persistence.
- [x] Honest M-Pesa callback trust: native Daraja `ResultURL` header/token/IP/`ConversationID`/receipt/amount verification, URL-token log redaction, exact whole-shilling STK Push validation (no silent rounding), and gateway HMAC + `X-Mpesa-Timestamp` replay protection.
- [x] Payment-gated subscription upgrade lifecycle (unpaid invoice -> verified callback -> plan activation; cancellation & failure never activate paid plans).
- [x] Real-workload financial concurrency & edge-case suite: concurrent cashier sales, concurrent stock purchase & sale, multi-day split customer & supplier repayments, closed-period reversal behavior, offline transaction replay idempotency, damaged/return stock valuation, and cash reconciliation with pending offline sales.
- [x] Explicit Alembic schema & incremental rollback checks (`upgrade head -> downgrade -> upgrade head`).
- [x] Frontend production build (`next build`) and money-math/i18n unit tests (`npm test`).

## Stage 2 — External Provider & Staging Verification (Required Before Pilot)

- [ ] Deploy staging stack with PostgreSQL 16, Redis, Celery Worker/Beat, and TLS reverse proxy.
- [ ] Run live Safaricom Daraja **sandbox** Transaction Status Query -> receive genuine Daraja `ResultURL` callback on `/api/v1/mpesa/daraja/callback` -> verify status upgrades from `verification_pending` to `provider_verified`.
- [ ] Run live Safaricom Daraja **sandbox** STK Push checkout -> receive payment callback -> verify subscription invoice transitions `pending_payment -> paid` and plan activates.
- [ ] Test live SMTP email delivery and Africa's Talking sandbox SMS delivery via the transactional `OutboxEvent` worker (confirm retry + dead-letter telemetry on induced failure).
- [ ] Execute `./infrastructure/backup/backup.sh` and `./infrastructure/backup/restore_verify.sh` on staging PostgreSQL and log verified restore time (RTO).
- [ ] Verify production error monitoring, log aggregation, and alerts for HTTP 5xx, dead-lettered outbox events, and `SecurityEvent` mismatch alerts.

## Stage 3 — Merchant Acceptance & Commercial Launch Gates

- [ ] Complete the 14-day Kenyan independent retailer pilot ([Merchant Acceptance Plan](MERCHANT_ACCEPTANCE_PLAN.md)) and publish the Pilot Acceptance Report.
- [ ] Validate real mobile performance and offline-sync recovery on mid-range Android devices over 3G/intermittent connectivity.
- [ ] Validate shopkeeper comprehension of "Actual Cash & M-Pesa" vs. "Estimated Safe to Spend on Stock (AWC)".
- [ ] Validate unit economics and willingness to pay across Starter (KES 199), Growth (KES 399), and Business (KES 799) tiers against hosting, SMS, M-Pesa, and support costs.
- [ ] Confirm production secrets rotation, `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `SEED_DEMO_ON_STARTUP=false`, and Data Protection Officer contact published per [Data Retention Policy](DATA_RETENTION.md).
