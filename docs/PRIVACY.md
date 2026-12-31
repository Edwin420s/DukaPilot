# Privacy & Kenya Data Protection Act, 2019 Alignment

DukaPilot is designed around data ownership and privacy-by-design for Kenyan and global retailers:

- **Tenant Ownership**: Every financial, customer, supplier, and inventory record belongs strictly to the Business Organization.
- **No Data Monetization**: Business financial data is never sold to lenders, brokers, or advertisers.
- **Platform Admin Isolation**: Platform administrators view operational health, subscription status, and security telemetry only — never raw tenant ledger balances without explicit time-limited authorization.
- **Data Minimization & PII Redaction**: Application logs automatically redact secrets, bearer tokens, and passwords.
- **User Rights & Portability**: Business owners can export a complete machine-readable archive of their shop data via `GET /api/v1/businesses/{id}/export-all` or directly inside Settings.
- **Commercial Launch Note**: Before live commercial scaling, complete formal ODPC controller/processor registration and legal review of data retention periods.
