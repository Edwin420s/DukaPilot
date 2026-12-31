# Merchant Acceptance & Field Pilot Plan (Kenya)

Before claiming commercial production readiness, DukaPilot must pass a structured **14-day field pilot** with **5–10 independent Kenyan retailers** (neighbourhood dukas, minimarts, hardware shops, and small wholesalers).

## 1. Pilot Objectives

1. **Daily Usability Without Training**: Confirm a non-technical shopkeeper can open the app, record sales/expenses, check who owes them, view safe-to-spend stock budget, and close the day's cash count in under 5 minutes without engineer assistance.
2. **Financial Trust & Opening Balance Accuracy**: Verify Day-1 onboarding (cash box, M-Pesa till, initial stock, existing paper-book customer debts & supplier bills) produces an accurate opening balance sheet and zero unexplained variances over 14 days.
3. **Working-Capital Comprehension**: Validate that shopkeepers clearly distinguish **Actual Cash & M-Pesa in Shop** from **Estimated Safe to Spend on Stock (AWC)**, understand why overdue/disputed debts count at 0%, and inspect the itemized supplier bills deducted from AWC.
4. **Mobile & Offline Field Reliability**: Verify Android Chrome PWA installation, offline transaction capture during 3G/Safaricom network drops, safe reconnection sync without duplicate entries, and clear visibility of pending-sync records during cash reconciliation.
5. **Commercial Willingness to Pay**: Measure daily active recording retention over 2+ weeks and test willingness to pay across Starter (KES 199/mo), Growth (KES 399/mo), and Business (KES 799/mo) against actual per-merchant hosting, SMS, and payment costs.

## 2. Merchant Acceptance Test Scenarios

| Scenario | Pass Criteria |
| --- | --- |
| **MAT-01: First-Time Onboarding** | Merchant sets up shop, starting Cash/M-Pesa, first product, and 1 carried-forward customer debt + supplier bill in < 5 minutes; opening dashboard matches paper book to the shilling. |
| **MAT-02: Busy Counter Rush (Multi-Cashier)** | Two staff record simultaneous cash and M-Pesa sales on separate phones; stock counts never go negative unexpectedly and daily totals match physical till count. |
| **MAT-03: Customer Credit & Split Repayment** | Merchant records credit sales, collects two partial repayments across different days (Cash + M-Pesa), and prints/shares a customer statement that customer and owner both agree matches. |
| **MAT-04: Supplier Restock & AWC Decision** | Merchant reviews itemized AWC card before ordering from wholesaler, confirms included due supplier bills, and makes a stock order without causing a cash shortfall for upcoming bills. |
| **MAT-05: Personal Withdrawal Separation** | Owner takes KES 2,000 for home use using "Owner Withdrawal"; Income Statement profit remains accurate and Cash Box balance drops by exactly KES 2,000. |
| **MAT-06: Offline Recording & Reconnect** | Merchant turns on airplane mode, records 5 sales + 1 expense, re-enables data, and verifies all 6 sync cleanly with zero duplicates even if the Sync button is tapped twice. |
| **MAT-07: End-of-Day Cash Reconciliation** | Merchant counts physical till & M-Pesa balance, investigates variance (or posts explicit variance adjustment), and closes the day cleanly. |
| **MAT-08: M-Pesa Verification Honesty** | Manual M-Pesa receipt codes clearly show "Manually Recorded" until Daraja confirms; mismatched amounts trigger an unmistakable alert and never show "Verified". |

## 3. Pilot Exit Report Template

At the conclusion of Day 14, publish `docs/MERCHANT_ACCEPTANCE_REPORT.md` containing:
- Cohort summary (shop types, transaction volume recorded, Android device models tested)
- Pass/fail results for `MAT-01` through `MAT-08`
- Ledger reconciliation audit across every pilot shop (0 unbalanced entries, 0 cross-tenant leaks, 0 silent duplicate offline syncs)
- Observed UX friction points resolved prior to general launch
- Retention and pricing validation summary
