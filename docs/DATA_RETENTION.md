# Data Retention, Portability & Account Deletion Policy

DukaPilot handles commercial financial records and personal contact details (shop owners, staff, customers, and suppliers) in alignment with the **Kenya Data Protection Act, 2019 (DPA)** and standard statutory bookkeeping requirements.

## 1. Data Retention Schedule

| Data Category | Retention Period | Rationale |
| --- | --- | --- |
| **Double-entry journal entries, transactions, invoices, reconciliations, tax & financial statements** | **7 years** from financial year-end (unless the shop owner explicitly requests full account erasure after exporting statutory records) | Aligns with Kenya Revenue Authority (KRA) and Companies Act commercial record-keeping periods |
| **Receipt image attachments** | Same as parent transaction (7 years or until account erasure) | Auditability of recorded expenses and supplier bills |
| **Customer & supplier contact profiles** | Active while the shop remains active; anonymized or deleted within **30 days** of verified deletion request | Data minimization under Kenya DPA 2019 |
| **User sessions & verification/reset tokens** | Expired sessions purged after **30 days**; one-time tokens purged after **7 days** | Security hygiene |
| **Audit logs (`audit_events`) & security logs (`security_events`)** | **2 years** (rolling archive), with PII redacted from structured application logs | Incident investigation and non-repudiation |
| **Database backups** | Daily snapshots retained **30 days**; monthly snapshots retained **12 months** (encrypted at rest) | Disaster recovery |

## 2. Data Portability (Export Before Deletion)

Every shop owner (`owner` role) can export their complete financial data at any time without lock-in:

- All 11 accounting reports in **PDF**, **Excel (.xlsx)**, and **CSV** via `/app/reports` (`GET /api/v1/businesses/{id}/reports/{report_key}/export`).
- Full Transaction & Journal Register, Customer Credit Statements, Supplier Statements, and Inventory Valuations in CSV/Excel.

## 3. Shop & Account Deletion Workflow

1. **Pre-Deletion Export Prompt**: Before deleting a shop or personal account, the owner exports their financial archive (CSV/Excel/PDF) for statutory tax compliance.
2. **Deletion Request & Grace Window**:
   - Owner initiates shop closure or account deletion (authenticated with password + active MFA if enabled).
   - Shop enters a **14-day soft-deactivation grace window** (`is_active = false`, all active `UserSession` rows immediately revoked, billing auto-renewal halted) to protect against accidental deletion or unauthorized insider action.
3. **Permanent Erasure (Day 15)**:
   - After the 14-day grace window (or immediately upon verified DPO-approved urgent erasure request):
     - Personal identifiers (user name, email, phone, customer/supplier contact details) are permanently erased or cryptographically scrubbed.
     - Tenant database records and uploaded receipt files are permanently deleted from primary storage.
     - Encrypted backup snapshots age out automatically per the 30-day rolling backup window.
4. **Data Subject Rights (Kenya DPA 2019)**:
   - Shop owners and end users may request access, correction, portability, or deletion of personal data via the operator's published Privacy / DPO contact channel, with response within **14 calendar days**.
