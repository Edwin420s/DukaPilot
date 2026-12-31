# DukaPilot — Daily Money Control for Independent Retailers

**Know what your shop earned today, where your money went, who owes you, and how much is safe to spend on your next stock order.**

DukaPilot is a complete, standalone business financial intelligence and working-capital control platform built for independent shops, minimarts, and small retailers (Kenya-first in English & Kiswahili, multi-currency ready globally).

## What Is Included (All 6 Phases Complete)

1. **Identity, Multi-Shop & Security**: Registration, login, server-managed HTTP-only session cookies + Bearer tokens, optional TOTP two-factor authentication (MFA), password recovery, email verification, account login throttling, strict multi-tenant isolation, RBAC (`owner`, `manager`, `cashier`, `accountant`, `viewer`), and append-only audit logs.
2. **Double-Entry Accounting & Financial Core**: Automatic Chart of Accounts per business with normal balance semantics, opening balances, accounting periods (open/close), immutable integer-minor-unit journal posting, controlled reversals with reasons, idempotency protection, receipt file attachments, and daily cash count reconciliation with variance adjustments.
3. **Retail Operations**: Customers & credit limits, credit sales, partial/full repayments, printable statements, dispute notes, reminders; suppliers, invoices, partial payments, wholesale price comparison; weighted-average inventory valuation, low-stock & slow-moving capital detection; shop operating expenses cleanly separated from owner personal withdrawals.
4. **Financial Intelligence & Grounded Advisor**: Configurable Available Working Capital (`AWC = AvailableCash + EligibleReceivables - ImmediateObligations - ProtectedReserves`), visual cash-flow & margin analytics, deterministic prioritized action recommendations, and grounded Business Advisor Q&A (optional Claude API adapter + deterministic grounded fallback in English and Kiswahili with prompt-injection boundaries).
5. **Offline-First PWA & Integrations**: PWA manifest & service worker, IndexedDB offline transaction drafts & pending-sync queue with explicit status badges (`Draft`, `Pending Sync`, `Confirmed`, `Conflict`), idempotent batch sync API, CSV import wizard with row-level preview & commit, M-Pesa Daraja adapter with verification status distinction (`Manually Recorded`, `Customer Confirmed`, `M-Pesa Verified`), and Email/SMS notification providers.
6. **Reports, Billing & Platform Governance**: All 11 accounting-derived financial reports with one-click **PDF**, **Excel (.xlsx)**, and **CSV** downloads; subscription plans (Free, Starter KES 199, Growth KES 399, Business KES 799), usage meters & billing invoices; privacy-preserving Platform Administration; Docker Compose, CI pipeline, PostgreSQL Row-Level Security migrations, and backup/restore scripts.

## Quick Start (Local Development)

### Option A — Run Backend & Frontend Locally (Fastest)

```bash
# 1. Start the Backend API (auto-creates database and seeds live demo shop)
cd dukapilot/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# 2. In a second terminal, start the Web App
cd dukapilot/frontend
npm install
npm run dev
```

Open **`http://localhost:3000`**.
Click **"Explore Live Demo Shop"** to step immediately into **Mama Amina's Minimart (Kilimani, Nairobi)** with 14 days of realistic ledger-verified records — or click **"Start Free"** to set up your own shop in 2 minutes.

### Option B — Full Docker Stack (PostgreSQL + Redis + Celery Worker + API + Web)

```bash
cd dukapilot
cp .env.example .env
docker compose up --build -d
```

## Verification & Automated Tests

```bash
# Backend financial integrity, tenant isolation, RBAC, AI guardrails & 12-step E2E acceptance
cd dukapilot/backend
.venv/bin/ruff check app tests
.venv/bin/pytest -v

# Frontend money math, EN/SW i18n parity & production build
cd dukapilot/frontend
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
- [Security](docs/SECURITY.md)
- [Privacy & Kenya DPA 2019](docs/PRIVACY.md)
- [User Guide](docs/USER_GUIDE.md)
- [Deployment & Backups](docs/DEPLOYMENT.md)
- [Delivery Roadmap Status](docs/ROADMAP.md)
