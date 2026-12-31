# Accounting Rules

- Store monetary values as integer minor units; never use binary floating point for money.
- Every posted journal entry must balance: total debits equal total credits.
- Posted entries are immutable. Corrections use reversing and replacement entries.
- Sales revenue is not profit.
- Credit sales create receivables; repayments reduce receivables.
- Supplier invoices create payables; supplier payments reduce payables.
- Owner drawings are equity movements, not operating expenses.
- Owner contributions are equity movements, not revenue.
- Inventory purchases and cost of goods sold must be represented consistently.
- Account normal balances must be defined before presenting balances as cash, profit or liabilities.
- Opening balances and reconciliation are required before asserting a reconciled financial position.
- Missing data must not be interpreted as zero.
- Every posting must be tenant-scoped, authorized, auditable and idempotent.
