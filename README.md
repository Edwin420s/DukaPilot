# DukaPilot — Daily Money Control for Independent Retailers

**Know what your shop earned today, where your money went, who owes you, and how much is safe to spend on your next stock order.**

DukaPilot is a standalone business financial intelligence and working-capital control platform built for independent shops, minimarts, and small retailers (Kenya-first in English & Kiswahili, multi-currency ready globally).

## Current Maturity Status

DukaPilot has a broad, tested application codebase across accounting, retail operations, working-capital intelligence, offline sync, and reporting, with PostgreSQL 16 fail-closed Row-Level Security verified in CI. External live-provider verification (live Safaricom Daraja credentials, live SMS/SMTP production traffic) and real-world Kenyan retailer pilot testing remain required gates before general commercial launch. See [Delivery Roadmap Status](docs/ROADMAP.md) and the [Release Checklist](docs/RELEASE_CHECKLIST.md) for the exact evidence-based breakdown.

## Core Capabilities

1. **Identity, Multi-Shop & Security**: Registration, login, HTTP-only `SameSite=Lax` cookie authentication with double-submit `X-CSRF-Token` validation (zero browser `localStorage` tokens), optional TOTP MFA, password recovery, email verification, account login throttling, fail-closed PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` with zero `app.bypass_rls` GUC), separated DB roles (`dukapilot`, `dukapilot_app`, `dukapilot_system`), RBAC (`owner`, `manager`, `cashier`, `accountant`, `viewer`), and append-only audit logs.
2. **Double-Entry Accounting & Financial Core**: Automatic Chart of Accounts per business with normal balance semantics, opening balances, accounting periods (open/close), immutable integer-minor-unit journal posting, controlled reversals with reasons, idempotency protection, receipt file attachments, and daily cash count reconciliation with variance adjustments.
3. **Retail Operations**: Customers & credit limits, credit sales, multi-day FIFO partial/full repayments, printable statements, dispute notes, reminders; suppliers, invoices, split partial payments, wholesale price comparison; weighted-average inventory valuation with PostgreSQL row-level locking (`FOR UPDATE`), low-stock & slow-moving capital detection; shop operating expenses cleanly separated from owner personal withdrawals.
4. **Financial Intelligence & Grounded Advisor**: Transparent, itemized Available Working Capital (`AWC = AvailableCash + EligibleReceivables - ImmediateObligations - ProtectedReserves`) clearly separated from physical cash on hand, visual cash-flow & margin analytics, deterministic prioritized action recommendations, and grounded Business Advisor Q&A (optional Claude API adapter + deterministic grounded fallback in English and Kiswahili).
5. **Offline-First PWA & Integrations**: PWA manifest & service worker, IndexedDB offline transaction drafts & pending-sync queue with explicit status badges (`Draft`, `Pending Sync`, `Confirmed`, `Conflict`), idempotent batch sync API, CSV import wizard with row-level preview & commit, M-Pesa Daraja Transaction Status Query + STK Push adapter with native Daraja callback & gateway webhook verification, and SMTP Email + Africa's Talking SMS delivery adapters with transactional outbox retries.
6. **Reports, Billing & Platform Governance**: 11 accounting-derived financial reports with one-click **PDF**, **Excel (.xlsx)**, and **CSV** downloads; payment-gated subscription plans (Free, Starter KES 199, Growth KES 399, Business KES 799) & billing invoices; privacy-preserving Platform Administration; Docker Compose, CI pipeline (including live PostgreSQL 16 RLS tests), and backup/restore scripts.

## Quick Start (Local Development)

Run all commands below from the root of the cloned `DukaPilot` repository:

### Option A — Run Backend & Frontend Locally (Fastest)

```bash
# 1. Start the Backend API (auto-creates local SQLite database and seeds live demo shop)
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# 2. In a second terminal from the repository root, start the Web App
cd frontend
npm install
npm run dev
```

Open **`http://localhost:3000`**.
Click **"Explore Live Demo Shop"** to step immediately into **Mama Amina's Minimart (Kilimani, Nairobi)** with 14 days of realistic ledger-verified records — or click **"Start Free"** to set up your own shop in 2 minutes.

### Option B — Full Docker Stack (PostgreSQL 16 + Redis + Celery Worker + API + Web)

```bash
cp .env.example .env
docker compose up --build -d
```

## Verification & Automated Tests

```bash
# Backend financial integrity, concurrency, tenant isolation, payment trust & E2E tests
cd backend
.venv/bin/ruff check app tests migrations
.venv/bin/pytest -v

# Frontend money math, EN/SW i18n parity & production build
cd frontend
npm test
npm run build
```

## Documentation

- [Product Specification](docs/PRODUCT_SPECIFICATION.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Accounting Rules](docs/ACCOUNTING_RULES.md)
- [Data Model](docs/DATA_MODEL.md)
- [API Specification](docs/API_SPECIFICATION.md)
- [AI Design & Guardrails](docs/AI_DESIGN.md)
- [Security Architecture](docs/SECURITY.md)
- [Privacy & Kenya DPA 2019](docs/PRIVACY.md)
- [Data Retention & Account Deletion](docs/DATA_RETENTION.md)
- [User Guide](docs/USER_GUIDE.md)
- [Deployment, Staging & Backup Restore](docs/DEPLOYMENT.md)
- [Release Readiness Checklist](docs/RELEASE_CHECKLIST.md)
- [Merchant Acceptance & Field Pilot Plan](docs/MERCHANT_ACCEPTANCE_PLAN.md)
- [Delivery Roadmap Status](docs/ROADMAP.md)
