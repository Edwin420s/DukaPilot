# API Specification

Base path: `/api/v1` · Health checks: `GET /health/live`, `GET /health/ready`

Authentication: Secure HTTP-only server-managed session cookies (`dukapilot_session`) AND `Authorization: Bearer <token>`. All monetary amounts use integer minor units (`amount_minor`). All business mutations support `Idempotency-Key`.

## Identity & Public
- `GET /plans` · `POST /contact`
- `POST /auth/register` · `POST /auth/login` · `POST /auth/demo-login` · `POST /auth/logout`
- `GET /auth/me` · `PATCH /auth/me`
- `GET /auth/sessions` · `DELETE /auth/sessions/{id}`
- `POST /auth/forgot-password` · `POST /auth/reset-password` · `POST /auth/verify-email`
- `POST /auth/mfa/setup` · `POST /auth/mfa/enable` · `POST /auth/mfa/disable`

## Businesses, Team & Accounting Governance
- `POST /businesses` · `GET /businesses` · `GET /businesses/{id}` · `PATCH /businesses/{id}`
- `POST /businesses/{id}/opening-balances`
- `GET /businesses/{id}/members` · `POST /businesses/{id}/members` · `PATCH /members/{id}/role` · `DELETE /businesses/{id}/members/{mid}`
- `GET /businesses/{id}/periods` · `POST /businesses/{id}/periods` · `POST /businesses/{id}/periods/{pid}/close` · `POST /businesses/{id}/periods/{pid}/reopen`

## Finance, Ledger, Transactions & Reconciliation
- `GET /businesses/{id}/overview` · `GET /businesses/{id}/accounts` · `POST /businesses/{id}/accounts`
- `POST /businesses/{id}/transactions` · `GET /businesses/{id}/transactions` · `GET /businesses/{id}/transactions/{tx_id}` · `POST /businesses/{id}/transactions/{tx_id}/reverse`
- `POST /businesses/{id}/journal-entries` · `GET /businesses/{id}/journal-entries` · `POST /businesses/{id}/journal-entries/{je_id}/reverse`
- `POST /businesses/{id}/reconciliations` · `GET /businesses/{id}/reconciliations` · `POST /businesses/{id}/reconciliations/{rid}/complete`
- `POST /businesses/{id}/attachments` · `GET /attachments/{att_id}/download?token=...`

## Customers, Suppliers, Inventory & Expenses
- `POST /businesses/{id}/customers` · `GET /businesses/{id}/customers` · `PATCH /businesses/{id}/customers/{cid}` · `GET /businesses/{id}/customers/{cid}/statement`
- `POST /businesses/{id}/credit-sales` · `PATCH /businesses/{id}/credit-sales/{cs_id}/dispute` · `POST /businesses/{id}/customer-payments` · `POST /businesses/{id}/customers/{cid}/remind`
- `POST /businesses/{id}/suppliers` · `GET /businesses/{id}/suppliers` · `GET /businesses/{id}/suppliers/{sid}/statement` · `GET /businesses/{id}/suppliers/price-comparisons`
- `POST /businesses/{id}/supplier-invoices` · `POST /businesses/{id}/supplier-payments` · `POST /businesses/{id}/suppliers/{sid}/remind`
- `POST /businesses/{id}/products` · `GET /businesses/{id}/products` · `PATCH /businesses/{id}/products/{pid}` · `POST /businesses/{id}/stock-movements` · `GET /businesses/{id}/stock-movements`
- `GET /businesses/{id}/inventory/summary` · `GET /businesses/{id}/inventory/low-stock` · `GET /businesses/{id}/inventory/valuation`
- `GET /businesses/{id}/expense-categories` · `POST /businesses/{id}/expense-categories` · `GET /businesses/{id}/expenses`

## Analytics, Intelligence, Reports, Sync, M-Pesa, Billing & Admin
- `GET /businesses/{id}/analytics/{dashboard|cash-flow|profitability|working-capital|credit-risk}`
- `GET /businesses/{id}/insights` · `GET /businesses/{id}/ai/recommendations` · `PATCH /businesses/{id}/ai/recommendations/{rid}` · `POST /businesses/{id}/ai/ask` · `GET /businesses/{id}/ai/history`
- `GET /businesses/{id}/reports/live/{report_type}` · `POST /businesses/{id}/reports` · `GET /businesses/{id}/reports` · `GET /businesses/{id}/reports/{rid}/download`
- `GET /imports/csv/templates/{import_type}` · `POST /businesses/{id}/imports/csv/preview` · `POST /businesses/{id}/imports/csv/commit`
- `POST /businesses/{id}/sync` · `GET /businesses/{id}/sync/history`
- `GET /businesses/{id}/mpesa/status` · `GET /businesses/{id}/mpesa/transactions` · `POST /businesses/{id}/mpesa/transactions` · `POST /mpesa/webhook`
- `GET /businesses/{id}/notifications` · `POST /businesses/{id}/notifications/{nid}/read` · `POST /businesses/{id}/notifications/read-all` · `GET/PATCH /businesses/{id}/notifications/preferences`
- `GET /businesses/{id}/billing` · `POST /businesses/{id}/billing/plan` · `GET /businesses/{id}/audit-logs` · `GET /businesses/{id}/export-all`
- `GET /admin/overview` · `PATCH /admin/users/{uid}/toggle-active`
