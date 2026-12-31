# Data Model

All business-owned tables include `business_id` with foreign keys, composite tenant indexes, non-negative monetary check constraints, and PostgreSQL Row-Level Security (`migrations/versions/0002_postgres_rls.py`). Monetary values use 64-bit integer minor units (`BigInteger`).

## Implemented Domains & Tables

- **Identity & Auth**: `users`, `user_sessions`, `auth_tokens`
- **Organizations & Access**: `businesses`, `memberships`
- **Accounting & Ledger**: `financial_accounts`, `accounting_periods`, `journal_entries`, `journal_lines`, `business_transactions`, `reconciliations`, `attachments`
- **Customers & Credit**: `customers`, `credit_sales`, `customer_payments`
- **Suppliers & Payables**: `suppliers`, `supplier_invoices`, `supplier_payments`
- **Inventory & Expenses**: `products`, `stock_movements`, `expense_categories`
- **Intelligence & Notifications**: `recommendations`, `model_runs`, `notifications`, `notification_preferences`
- **Integrations, Sync & Reports**: `mpesa_transactions`, `sync_operations`, `idempotency_records`, `report_exports`
- **Billing, Audit, Security & Outbox**: `subscriptions`, `billing_invoices`, `audit_events`, `security_events`, `outbox_events`, `contact_inquiries`
