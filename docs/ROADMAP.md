# Delivery Roadmap & Evidence-Based Verification Status

DukaPilot distinguishes strictly between **implemented source code**, **CI-verified behavior**, **external sandbox/provider verification**, and **production merchant validation**. No feature is marked production-ready until every column has verified evidence.

| Phase / Workstream | Implemented & Automated-Tested | Verified in CI (incl. PostgreSQL 16 RLS) | Externally Verified (Staging / Live Credentials) | Production Deployed & Merchant-Validated |
| --- | --- | --- | --- | --- |
| **Phase 1 — Identity, Multi-Shop, Cookie/CSRF Auth, RBAC & Audit** | Yes (`pytest`, cookie/CSRF & RBAC suites) | Yes (`backend` & `frontend` CI jobs) | Pending staging deployment | Pending merchant pilot |
| **Phase 2 — Double-Entry Ledger, Periods, Reversals, Reconciliation & Fail-Closed RLS** | Yes (`test_accounting_integrity.py`, `test_rls_and_csrf_security.py`, `test_workload_concurrency_and_edge_cases.py`) | Yes (live PostgreSQL 16 `postgres-rls` job under `dukapilot_app` `NOBYPASSRLS`) | Pending staging soak & restore drill | Pending merchant pilot |
| **Phase 3 — Retail Operations (Credit, Suppliers, Weighted-Avg Inventory, Expenses/Drawings)** | Yes (concurrent cashier sales, split repayments, returns/damage valuation tests) | Yes (`backend` CI job) | Pending staging soak | Pending merchant pilot |
| **Phase 4 — Itemized Working Capital (AWC), Analytics & Grounded Advisor** | Yes (deterministic rules, itemized obligations, prompt-injection tests) | Yes (`backend` CI job) | Optional live Anthropic API key check pending staging | Pending merchant AWC comprehension tests |
| **Phase 5 — Offline PWA Sync, CSV Imports, Daraja M-Pesa & SMTP/SMS Outbox** | Yes (mocked Daraja OAuth/Query/STK, native callback & gateway webhook, offline replay & SMTP/AT adapter tests) | Yes (`backend` & `frontend` CI jobs) | Pending live Safaricom Daraja sandbox & Africa's Talking sandbox tests | Pending field mobile & intermittent-network tests |
| **Phase 6 — Financial Reports, Payment-Gated Billing, Platform Admin & Ops** | Yes (11 reports PDF/XLSX/CSV, unpaid->paid billing lifecycle, explicit Alembic migrations) | Yes (`backend`, `postgres-rls`, `frontend` CI jobs) | Pending live Daraja STK billing callback & production monitoring setup | Pending pricing & retention validation with Kenyan retailers |

## Next Milestones Before Commercial Launch

1. **Staging Environment & External Provider Verification**: Deploy to staging with Safaricom Daraja sandbox credentials, Africa's Talking sandbox, SMTP relay, and verified backup-restore execution (see [Deployment Runbook](DEPLOYMENT.md) and [Release Checklist](RELEASE_CHECKLIST.md)).
2. **Kenyan Merchant Field Pilot**: Execute the 14-day [Merchant Acceptance Plan](MERCHANT_ACCEPTANCE_PLAN.md) with independent duka/minimart owners to validate daily workflow speed, offline sync reliability, AWC comprehension, and pricing willingness to pay.
3. **Production Go-Live**: Complete every gate in [Release Checklist](RELEASE_CHECKLIST.md) including error monitoring, alerting, and data retention operations.
