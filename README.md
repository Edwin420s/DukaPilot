# DukaPilot — Daily Money Control & Safe-to-Spend Intelligence for Independent Shops

> **Know what your shop earned today, where every shilling went, who owes you, who you must pay, and how much is genuinely safe to spend on your next stock order.**

DukaPilot is a complete business money-control and working-capital platform designed for **independent retail shops, neighbourhood dukas, minimarts, hardware stores, pharmacies, boutiques, and small wholesalers**. It is built Kenya-first in **English and Kiswahili**, works even when internet drops, and supports multi-currency businesses (`KES`, `UGX`, `TZS`, `RWF`, `USD`).

Whether you are a **shop owner, store manager, investor, partner, or software engineer**, this guide explains everything DukaPilot does, how to use it day-to-day, how its money logic works, what is verified today, and how to run or deploy it.

---

## Table of Contents

1. [The Problem DukaPilot Solves](#1-the-problem-dukapilot-solves)
2. [Who DukaPilot Is For](#2-who-dukapilot-is-for)
3. [How "Safe to Spend on Stock" Works (Plain-Language Example)](#3-how-safe-to-spend-on-stock-works-plain-language-example)
4. [Complete Product Guide — Everything DukaPilot Does](#4-complete-product-guide--everything-dukapilot-does)
5. [How a Shopkeeper Uses DukaPilot Every Day (Step-by-Step)](#5-how-a-shopkeeper-uses-dukapilot-every-day-step-by-step)
6. [Team Roles & What Each Staff Member Can Do](#6-team-roles--what-each-staff-member-can-do)
7. [Simple, Transparent Pricing Plans](#7-simple-transparent-pricing-plans)
8. [Try the Live Interactive Demo Shop](#8-try-the-live-interactive-demo-shop)
9. [Current Verification & Launch Readiness Status](#9-current-verification--launch-readiness-status)
10. [For Engineers, Security Auditors & Operators (Technical Guide)](#10-for-engineers-security-auditors--operators-technical-guide)
11. [Full Documentation Library](#11-full-documentation-library)

---

## 1. The Problem DukaPilot Solves

Most small retail shops do not fail because they lack customers — they get squeezed because **cash flow is invisible**:

- Money enters through **physical cash**, **M-Pesa till**, and **bank transfers** at the same time.
- Trusted customers buy on **credit** and pay back in pieces over several days.
- Wholesalers deliver stock on **supplier credit** with different due dates.
- Owners naturally take money from the till for **personal or family needs** — and when home spending gets mixed with shop rent or electricity, nobody can tell whether the shop is actually profitable.
- On **restock day**, a shopkeeper looks at KES 35,000 in Cash and M-Pesa and orders stock — only to get hit two days later by a supplier invoice and rent that were already claiming that money.

A standard POS only tells you *what was sold*. **DukaPilot answers the six financial questions every shop owner actually lives with:**

| Everyday Question | What DukaPilot Shows You Clearly |
| --- | --- |
| **How much money do I actually hold right now?** | Live Cash Box, M-Pesa Business Till, and Bank balances — plus when each was last counted |
| **Did my shop actually make profit?** | Revenue minus real Cost of Goods Sold and Shop Expenses — strictly separated from Owner Personal Withdrawals |
| **Who owes my shop money?** | Every customer's exact balance, overdue bills, disputed items, and printable statement |
| **Who must I pay soon?** | Every unpaid supplier bill, due dates, overdue alerts, and split payment history |
| **How much is safe to spend on new stock today?** | Itemized **Estimated Safe-to-Spend Working Capital** — unmistakably separated from raw cash in the till |
| **What needs my attention right now?** | Prioritized plain-language alerts for overdue customer debts, due supplier bills, low fast-moving stock, and cash tied up in slow movers |

---

## 2. Who DukaPilot Is For

- **Neighbourhood Dukas & Minimarts** managing daily cash, M-Pesa, regular credit customers, and frequent wholesale restocks.
- **Hardware Shops, Pharmacies, Cosmetics & Clothing Boutiques** tracking hundreds of products, margins, damaged/returned items, and multiple suppliers.
- **Multi-Branch or Growing Shops** employing cashiers and managers who need strict permissions (so staff can record counter sales without seeing owner profits or deleting history).
- **Shopkeepers & Accountants Together**: Owners see plain everyday language (*"Cash Box"*, *"Customer Credit"*, *"Safe to Spend"*), while accountants and lenders can export balanced double-entry **Income Statements, Balance Sheets, Cash-Flow Statements, and Trial Balances** in one click.

---

## 3. How "Safe to Spend on Stock" Works (Plain-Language Example)

DukaPilot never treats **"Safe to Spend on Stock" (Available Working Capital)** as extra cash in your drawer. Both numbers are always shown side by side, and you can expand the exact calculation on the dashboard at any time:

$$\text{Safe to Spend} = \text{Actual Cash \& M-Pesa} + \text{Eligible Customer Credit} - \text{Supplier Bills Due Soon} - \text{Safety Reserve}$$

### Real Shop Example (Mama Amina's Minimart)

Suppose your shop has:
- **Actual Cash & M-Pesa in Shop:** `KES 30,000` (Cash Box `KES 12,000` + M-Pesa Till `KES 18,000`)
- **Customer Credit Owed to You:** `KES 14,000` total:
  - `KES 8,000` is current (not yet overdue) -> your shop's conservative rule counts `50%` = **`+ KES 4,000`**
  - `KES 4,000` is **overdue** -> counted at **`0%`** (DukaPilot never lets you spend risky overdue debt)
  - `KES 2,000` is **disputed** -> counted at **`0%`**
- **Supplier Bills Due Within 14 Days (or already overdue):** **`- KES 11,000`**
  - *Unga Millers Ltd (`INV-104`, due in 3 days):* `- KES 7,000`
  - *Kapa Distributors (`INV-209`, due in 9 days):* `- KES 4,000`
  - *(A third bill of `KES 9,000` due in 30 days is noted separately and not deducted yet.)*
- **Protected Safety Reserve** (e.g., `10%` of cash + `KES 5,000` rent buffer): **`- KES 8,000`**

**Result on Your Dashboard:**
- **Actual Cash & M-Pesa in Shop:** `KES 30,000` *(actual physical/digital money you hold today)*
- **Estimated Safe to Spend on Stock:** **`KES 15,000`** *(what you can spend on new stock today without starving rent or upcoming supplier bills)*

Every reserve percentage, receivable rule, and supplier window is customizable by the shop owner in **Analytics → Reserve Rules**.

---

## 4. Complete Product Guide — Everything DukaPilot Does

### Everyday Money & Cash Control (`/app`, `/app/money`, `/app/transactions`, `/app/expenses`)
- **Fast Quick-Record Drawer**: Record a Cash/M-Pesa Sale, Credit Sale, Shop Expense, Customer Repayment, Stock Restock, Supplier Payment, Money Transfer (e.g. M-Pesa to Cash), or Owner Withdrawal in seconds from any screen.
- **Owner Withdrawals Kept Separate from Shop Expenses**: Taking KES 2,000 for home use lowers your Cash Box honestly *without* falsely shrinking your shop's true profit margin.
- **Daily Cash & M-Pesa Count Reconciliation**: Enter the physical notes in your drawer or M-Pesa till balance; DukaPilot compares it against your expected ledger balance, highlights any overage/shortage, and lets you investigate or post an explicit variance adjustment.
- **Audit-Safe Corrections (No Silent Deleting)**: Posted entries cannot be quietly erased. Mistakes are corrected through transparent reversals with a reason and timestamp, plus accounting period closing to lock finished months.
- **Receipt Attachments**: Snap or upload supplier/expense receipts directly onto transactions with private, expiring download links.

### Customers & Credit Book (`/app/customers`)
- Track every credit customer, phone number, credit limit (automatically warns/blocks exceeding the limit), total owed, and overdue balance.
- Collect **partial or full repayments** across multiple days and payment methods (Cash, M-Pesa, Bank) with automatic oldest-bill-first (FIFO) allocation.
- Mark contested bills as **Disputed** with a note (immediately excluding them from Safe-to-Spend).
- Generate clean **Customer Statements** showing every charge, repayment, and running balance, plus send debt reminders.

### Suppliers & Smart Restocking (`/app/suppliers`)
- Track all wholesalers, unpaid supplier bills, due dates, overdue alerts, and multi-day split payments.
- **Wholesale Price Comparison**: Automatically compares buying costs across suppliers for the same product so you know where you get the best margin before reordering.

### Stock & Inventory Valuation (`/app/inventory`)
- Automatic **weighted-average cost** calculation as restock prices change.
- Tracks **sales, purchases, customer returns, supplier returns, damaged/expired goods, and stock adjustments** — keeping physical stock value synchronized with your accounting ledger.
- Prevents accidental negative overselling even when two cashiers ring up the last items at the exact same second.
- Flags **low-stock fast sellers** and **slow-moving stock** tying up working capital.
- **Bulk CSV Import Wizard**: Bring in an entire existing Excel/CSV product list with row-by-row validation preview before saving.

### Grounded Business Advisor in English & Kiswahili (`/app/assistant`, `/app/analytics`)
- Ask plain questions in **English or Kiswahili** — for example: *"Can I safely spend KES 12,000 on flour today?"* or *"Ni nani ananidai pesa nyingi zaidi?"*
- **Zero Made-Up Numbers**: Every answer is grounded strictly in live calculated balances, receivables, payables, stock, and working-capital figures — showing exactly where each figure came from.
- Works **with or without an external AI key**: a built-in deterministic financial engine always delivers accurate answers even if external AI is disabled or offline.

### Works Offline on Phones & Computers (PWA)
- Installable directly on Android Chrome or desktop as a lightweight app.
- When internet drops at the counter, keep recording sales and expenses into your local device queue with unmistakable badges: **`Draft`**, **`Pending Sync`**, **`Confirmed`**, or **`Conflict`**.
- When signal returns, syncs cleanly with duplicate protection (tapping Sync twice or flaky 3G retries never double-count a sale or double-deduct stock).

### Honest M-Pesa Tracking (`/app/money`)
DukaPilot never pretends a manually typed M-Pesa code has been verified by Safaricom. Every M-Pesa record clearly displays its true state:
- **`Manually Recorded`** — typed by cashier at counter
- **`Customer Confirmed`** — customer showed SMS confirmation
- **`Verification Pending`** — genuine Safaricom Daraja status query submitted, awaiting provider callback
- **`M-Pesa Verified`** — independently confirmed by authenticated Daraja callback matching transaction ID, receipt code, and exact amount
- **`Mismatch Flagged`** — provider reported a different amount or receipt; triggers an immediate critical alert

### All 11 Accounting Reports — PDF, Excel & CSV (`/app/reports`)
Every report is calculated directly from your balanced double-entry ledger and exports in one click to **PDF**, **Excel (`.xlsx`)**, or **CSV**:
1. **Daily Cash & M-Pesa Summary**
2. **Income Statement (Profit & Loss)**
3. **Cash-Flow Statement**
4. **Balance Sheet**
5. **Trial Balance**
6. **Customer Debt & Aging Report**
7. **Supplier Payables Report**
8. **Inventory Valuation Report**
9. **Operating Expenses Breakdown**
10. **Product Profitability & Margin Report**
11. **Cash Reconciliation Variance Report**

---

## 5. How a Shopkeeper Uses DukaPilot Every Day (Step-by-Step)

### Day 1 — 2-Minute Guided Shop Setup (`/onboarding`)
1. **Tell us about your shop:** Enter shop name, shop type, town/estate, and currency. DukaPilot automatically creates your Cash Box, M-Pesa Till, Bank account, and everyday expense categories.
2. **Enter starting money:** Type how much money is currently in your Cash Box, M-Pesa Till, and Business Bank account.
3. **Add your first product *(and optional notebook balances)*:** Add a fast-selling item — and if you are moving from a paper book, optionally expand the migration box to enter an existing customer debt or unpaid supplier bill so Day-1 Safe-to-Spend is accurate immediately.

### Your Daily Shop Routine
1. **Morning (1 min):** Open Dashboard → see **Actual Cash & M-Pesa**, **Estimated Safe to Spend**, and any supplier bills due soon or low-stock items.
2. **During the day (10 sec per entry):** Tap **Record Sale**, **Record Expense**, **Collect Credit**, or **Personal Withdrawal** — works online or offline.
3. **Before calling a wholesaler (30 sec):** Expand **"See exact calculation & bills included"** on the Safe-to-Spend card so you order stock confidently without missing upcoming bills.
4. **Closing time (2 min):** Open **Money → Count Cash Now**, enter physical drawer cash and M-Pesa balance, resolve any variance, and close your day with clean numbers.
5. **End of month (1 min):** Open **Reports**, download your **Income Statement** or **Balance Sheet** in PDF/Excel, and close the completed accounting period so historical records stay locked.

---

## 6. Team Roles & What Each Staff Member Can Do

| Role | Everyday Use Case | Key Permissions |
| --- | --- | --- |
| **Owner** | Shop proprietor | Full access: money, profit reports, team invites, reserve rules, period closing, billing, reversals, data export |
| **Manager** | Trusted shop supervisor | Daily operations, inventory, suppliers, customer credit, reconciliations, operational reports (no billing or owner removal) |
| **Cashier** | Counter staff | Fast sales, customer repayments, basic expenses & stock viewing — cannot view owner net profit, alter reserves, or reverse entries |
| **Accountant** | Bookkeeper / tax advisor | Full read/export access to all 11 reports, journals, periods, reconciliations, and audit history |
| **Viewer** | Silent partner / lender | Read-only financial overview and reports without ability to record or modify entries |

---

## 7. Simple, Transparent Pricing Plans

| Plan | Monthly Price | Designed For |
| --- | --- | --- |
| **Free** | `KES 0` | Solo shop getting started with daily cash, M-Pesa, stock, and working-capital basics |
| **Starter** | `KES 199` | Active duka adding customer credit tracking, supplier bills, and PDF/Excel reports |
| **Growth** | `KES 399` | Busy minimart with staff roles, M-Pesa verification workflows, SMS/email reminders, and full analytics |
| **Business** | `KES 799` | Multi-shop retailers needing multi-branch management, advanced exports, and priority support |

*(Paid upgrades follow a strict payment-gated lifecycle: plan selected → unpaid invoice created → verified payment confirmation → plan activated. Failed or cancelled checkouts never activate paid tiers. Commercial willingness-to-pay validation is scheduled in the upcoming Kenyan retailer pilot.)*

---

## 8. Try the Live Interactive Demo Shop

You can explore DukaPilot in full before creating an account:
- Open the web app and click **"Explore Live Demo Shop"** to step immediately into **Mama Amina's Minimart (Kilimani, Nairobi)** — pre-loaded with 14 days of balanced, ledger-verified sales, M-Pesa records, customer credit, supplier invoices, stock movements, expenses, owner withdrawals, and reconciliations.
- Every number you see in the demo comes from live double-entry accounting calculations — zero hardcoded charts or static mock tables — and you can reset the demo anytime.

---

## 9. Current Verification & Launch Readiness Status

DukaPilot strictly separates **implemented & CI-tested software** from **external live-provider and field-pilot validation**:

| Area | Current Status |
| --- | --- |
| Core Accounting, Working Capital, Retail Operations, 11 Reports & Offline Sync | Implemented and automated-tested (`pytest`, `vitest`, `next build`, full live web E2E) |
| Fail-Closed Multi-Tenant Security & Structural DB Role Isolation | Verified in CI on **live PostgreSQL 16** (including concurrent cashier locking and `app.bypass_rls` denial) |
| Live Safaricom Daraja Sandbox/Production & Live SMS/SMTP Traffic | Adapter and callback validation implemented & unit-tested; **live staging credential tests pending** |
| Real-World Kenyan Retailer Usability, Mobile Offline Field Reliability & Pricing | **14-day pilot planned** ([Merchant Acceptance Plan](docs/MERCHANT_ACCEPTANCE_PLAN.md)) before general commercial launch |

See [Delivery Roadmap Status](docs/ROADMAP.md) and [Release Readiness Checklist](docs/RELEASE_CHECKLIST.md) for full evidence tracking.

---

## 10. For Engineers, Security Auditors & Operators (Technical Guide)

### Stack & Architecture Overview
- **Backend (`backend/`)**: Python 3.12+, FastAPI, SQLAlchemy 2, Alembic explicit migrations, Argon2id password hashing, integer minor-unit double-entry accounting ledger, Celery + Redis background workers, ReportLab (PDF) & OpenPyXL (`.xlsx`) exports, optional Anthropic Claude adapter with deterministic grounded fallback.
- **Frontend (`frontend/`)**: Next.js 15 App Router PWA, React, Tailwind CSS, IndexedDB offline sync queue + Service Worker, English/Kiswahili i18n parity, Vitest unit tests.
- **Database & Infrastructure**: PostgreSQL 16 (production/CI) or SQLite (zero-config local dev), Redis 7, Docker Compose (`docker-compose.yml` for dev, `docker-compose.prod.yml` for staging/prod), GitHub Actions CI (`.github/workflows/ci.yml`), backup & restore verification scripts (`infrastructure/backup/`).

### Key Security & Integrity Guarantees
- **Structural API/Worker Privilege Isolation**: Three PostgreSQL roles (`infrastructure/postgres/init-roles.sql`) — `dukapilot` (one-shot `migrate` container only), `dukapilot_app` (`NOSUPERUSER NOBYPASSRLS`, the **only** credential given to the HTTP `backend` API container), and `dukapilot_system` (`NOSUPERUSER BYPASSRLS`, isolated strictly inside the `worker` container via `app/workers/system_db.py`). `app/core/database.py` constructs no privileged engine, and production startup fails fast if `SYSTEM_DATABASE_URL` is ever exposed to `PROCESS_ROLE=api`.
- **Fail-Closed PostgreSQL RLS (Zero Bypass GUC)**: All 27 tenant tables and `journal_lines` enforce `FORCE ROW LEVEL SECURITY` with `USING` + `WITH CHECK` strictly requiring `app.current_business_id` (`0002_postgres_rls.py`, `0004_remove_rls_bypass_guc.py`). Narrow `SECURITY DEFINER` SQL functions (`0004`, `0005`) resolve only webhook `business_id` and non-PII admin aggregate metrics.
- **Cookie-Only Browser Auth + CSRF + CSP**: HTTP-only `SameSite=Lax` server-managed session cookies (`zero` tokens in `localStorage`), server-bound double-submit `X-CSRF-Token` validation on mutations, TOTP MFA, account lockout throttling, and strict CSP/HSTS headers.
- **Payment & Ledger Integrity**: Exact whole-shilling STK Push validation (fractional cents rejected `422` rather than silently rounded), honest native Daraja `ResultURL` token/Bearer/IP/`ConversationID`/amount/receipt verification plus gateway HMAC + timestamp replay checks, URL-token log redaction, PostgreSQL `FOR UPDATE` + atomic SQL stock guards preventing concurrent cashier oversells, and immutable balanced journal posting.

### Quick Start — Run Locally (From Repository Root)

#### Option A — Local Python & Node (Fastest, Zero Docker Needed)
```bash
# 1. Start the Backend API (auto-creates local SQLite DB and seeds Mama Amina's live demo shop)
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
Open **`http://localhost:3000`** (API docs at `http://localhost:8000/docs`).

#### Option B — Local Full Stack via Docker Compose (PostgreSQL 16 + Redis + Migrate + API + Worker + Web)
```bash
cp .env.example .env
docker compose up --build -d
```

#### Option C — Production / Staging Stack (Requires All Secrets & Unique Role Passwords)
```bash
# Populate unique secrets and role passwords in your environment / secrets manager first
docker compose -f docker-compose.prod.yml up --build -d
```

### Run Automated Verification Locally
```bash
# Backend lint, explicit Alembic upgrade/rollback cycle, and full test suite
cd backend
.venv/bin/ruff check app tests migrations
DATABASE_URL=sqlite:///./mig_check.db .venv/bin/alembic upgrade head
DATABASE_URL=sqlite:///./mig_check.db .venv/bin/alembic downgrade 0004_rls_security_definer
DATABASE_URL=sqlite:///./mig_check.db .venv/bin/alembic upgrade head
rm -f mig_check.db
.venv/bin/pytest -v

# Frontend money-math, EN/SW localization parity, and production build
cd ../frontend
npm test
npm run build
```

---

## 11. Full Documentation Library

| Audience | Document | What It Covers |
| --- | --- | --- |
| **Shop Owners & Teams** | [User Guide](docs/USER_GUIDE.md) | Everyday walkthrough for recording money, credit, stock, and cash counts |
| **Product & Investors** | [Product Specification](docs/PRODUCT_SPECIFICATION.md) | Complete product vision, workflows, working-capital design, and guardrails |
| **Product & Pilots** | [Merchant Acceptance & Field Pilot Plan](docs/MERCHANT_ACCEPTANCE_PLAN.md) | 14-day Kenyan retailer field validation protocol and exit criteria |
| **Accountants & Finance** | [Accounting Rules](docs/ACCOUNTING_RULES.md) | Double-entry chart of accounts, normal balances, reversals, periods, and reconciliation |
| **Legal & Compliance** | [Privacy & Kenya DPA 2019](docs/PRIVACY.md) · [Data Retention & Deletion](docs/DATA_RETENTION.md) | Statutory 7-year ledger retention, data export portability, and account deletion workflow |
| **Engineers** | [System Architecture](docs/SYSTEM_ARCHITECTURE.md) · [Data Model](docs/DATA_MODEL.md) · [API Specification](docs/API_SPECIFICATION.md) | Modular architecture, schema design, and REST API reference |
| **AI Safety** | [AI Design & Guardrails](docs/AI_DESIGN.md) | Deterministic grounding, EN/SW advisor behavior, and prompt-injection defense |
| **Security & DevOps** | [Security Architecture](docs/SECURITY.md) · [Deployment & Restore Runbook](docs/DEPLOYMENT.md) | Role separation, RLS design, callback security, staging setup, and backup restore drills |
| **Governance** | [Release Readiness Checklist](docs/RELEASE_CHECKLIST.md) · [Delivery Roadmap Status](docs/ROADMAP.md) | Evidence-based distinction between implemented, CI-verified, staged, and launched |
