from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.entities import (
    AccountingPeriod,
    Business,
    ExpenseCategory,
    FinancialAccount,
    JournalEntry,
    JournalLine,
)
from app.services.audit_service import enqueue_outbox, record_audit

# Default Chart of Accounts seeded for every independent retail business
# (code, name, category, normal_balance, account_type, is_payment_account, is_system, provider_name)
DEFAULT_CHART_OF_ACCOUNTS = [
    ("1000", "Cash Box", "asset", "debit", "cash", True, True, "Cash"),
    ("1010", "M-Pesa Till", "asset", "debit", "mobile_money", True, True, "Safaricom M-Pesa"),
    ("1020", "Business Bank", "asset", "debit", "bank", True, True, "Bank"),
    ("1100", "Customer Credit (Receivables)", "asset", "debit", "receivable", False, True, ""),
    ("1200", "Shop Inventory", "asset", "debit", "inventory", False, True, ""),
    ("2000", "Supplier Balances (Payables)", "liability", "credit", "payable", False, True, ""),
    ("3000", "Owner Capital", "equity", "credit", "equity", False, True, ""),
    ("3100", "Personal Withdrawals (Drawings)", "equity", "debit", "drawings", False, True, ""),
    ("4000", "Sales Revenue", "revenue", "credit", "revenue", False, True, ""),
    ("4100", "Other Business Income", "revenue", "credit", "revenue", False, True, ""),
    ("5000", "Cost of Goods Sold", "expense", "debit", "cogs", False, True, ""),
    ("5100", "Stock Loss & Adjustments", "expense", "debit", "adjustment", False, True, ""),
    ("6000", "Rent", "expense", "debit", "operating_expense", False, True, ""),
    ("6010", "Electricity", "expense", "debit", "operating_expense", False, True, ""),
    ("6020", "Water", "expense", "debit", "operating_expense", False, True, ""),
    ("6030", "Transport & Delivery", "expense", "debit", "operating_expense", False, True, ""),
    ("6040", "Employee Wages", "expense", "debit", "operating_expense", False, True, ""),
    ("6050", "Internet & Airtime", "expense", "debit", "operating_expense", False, True, ""),
    ("6060", "Packaging & Bags", "expense", "debit", "operating_expense", False, True, ""),
    ("6070", "Repairs & Maintenance", "expense", "debit", "operating_expense", False, True, ""),
    ("6080", "Licences & Permits", "expense", "debit", "operating_expense", False, True, ""),
    ("6090", "Marketing & Promotions", "expense", "debit", "operating_expense", False, True, ""),
    ("6100", "Other Operating Expenses", "expense", "debit", "operating_expense", False, True, ""),
    ("6900", "Cash Over / Short Variance", "expense", "debit", "adjustment", False, True, ""),
]

DEFAULT_EXPENSE_CATEGORY_CODES = [
    ("Rent", "6000"),
    ("Electricity", "6010"),
    ("Water", "6020"),
    ("Transport", "6030"),
    ("Employee wages", "6040"),
    ("Internet", "6050"),
    ("Packaging", "6060"),
    ("Repairs", "6070"),
    ("Licences", "6080"),
    ("Marketing", "6090"),
    ("Other operating expenses", "6100"),
]


def seed_default_coa_and_categories(db: Session, business: Business) -> dict[str, FinancialAccount]:
    by_code: dict[str, FinancialAccount] = {}
    for code, name, category, normal_bal, acct_type, is_pay, is_sys, provider in DEFAULT_CHART_OF_ACCOUNTS:
        existing = (
            db.query(FinancialAccount)
            .filter_by(business_id=business.id, code=code)
            .first()
        )
        if not existing:
            acc = FinancialAccount(
                business_id=business.id,
                code=code,
                name=name,
                category=category,
                normal_balance=normal_bal,
                account_type=acct_type,
                is_payment_account=is_pay,
                is_system=is_sys,
                provider_name=provider,
                currency=business.currency,
            )
            db.add(acc)
            db.flush()
            by_code[code] = acc
        else:
            by_code[code] = existing

    for cat_name, code in DEFAULT_EXPENSE_CATEGORY_CODES:
        existing_cat = (
            db.query(ExpenseCategory)
            .filter_by(business_id=business.id, name=cat_name)
            .first()
        )
        if not existing_cat:
            db.add(
                ExpenseCategory(
                    business_id=business.id,
                    name=cat_name,
                    account_id=by_code[code].id,
                    is_default=True,
                )
            )
    db.flush()
    return by_code


def get_system_account(db: Session, business_id: str, code: str) -> FinancialAccount:
    acc = db.query(FinancialAccount).filter_by(business_id=business_id, code=code).first()
    if not acc:
        raise HTTPException(
            status_code=500,
            detail=f"Required accounting ledger account ({code}) is missing for this business.",
        )
    return acc


def check_accounting_period_open(db: Session, business_id: str, target_date: date) -> None:
    closed = (
        db.query(AccountingPeriod)
        .filter(
            AccountingPeriod.business_id == business_id,
            AccountingPeriod.status == "closed",
            AccountingPeriod.start_date <= target_date,
            AccountingPeriod.end_date >= target_date,
        )
        .first()
    )
    if closed:
        raise HTTPException(
            status_code=422,
            detail=f"Accounting period '{closed.name}' ({closed.start_date} to {closed.end_date}) is closed. Reopen it before posting to this date.",
        )


def post_balanced_entry(
    db: Session,
    *,
    business_id: str,
    user_id: str,
    reference: str,
    description: str,
    currency: str,
    lines: list[dict],
    entry_date: date | None = None,
    source_type: str = "manual_journal",
    source_id: str | None = None,
    reverses_entry_id: str | None = None,
    commit: bool = True,
) -> JournalEntry:
    """Core immutable double-entry posting engine.

    Enforces:
    - Integer minor units only (never floats)
    - Sum(debits) == Sum(credits) and > 0
    - Every line has strictly one non-zero side (debit XOR credit)
    - All accounts belong to the same business_id and currency
    - Entry date is not in a closed accounting period
    - Append-only AuditEvent + OutboxEvent created in the same database transaction
    """
    if not lines or len(lines) < 2:
        raise HTTPException(status_code=422, detail="A journal entry requires at least two lines.")

    effective_date = entry_date or datetime.now(timezone.utc).date()
    check_accounting_period_open(db, business_id, effective_date)

    debit_total = 0
    credit_total = 0
    for line in lines:
        d = line.get("debit_minor", 0)
        c = line.get("credit_minor", 0)
        if not isinstance(d, int) or not isinstance(c, int) or isinstance(d, bool) or isinstance(c, bool):
            raise HTTPException(status_code=422, detail="Monetary amounts must be integer minor units.")
        if d < 0 or c < 0:
            raise HTTPException(status_code=422, detail="Debit and credit amounts cannot be negative.")
        if (d > 0 and c > 0) or (d == 0 and c == 0):
            raise HTTPException(status_code=422, detail="Each journal line must contain either a debit or a credit.")
        debit_total += d
        credit_total += c

    if debit_total <= 0 or debit_total != credit_total:
        raise HTTPException(
            status_code=422,
            detail="Journal entry must have equal, positive debit and credit totals.",
        )

    account_ids = {line["account_id"] for line in lines}
    accounts = (
        db.query(FinancialAccount)
        .filter(
            FinancialAccount.business_id == business_id,
            FinancialAccount.id.in_(account_ids),
        )
        .all()
    )
    if len(accounts) != len(account_ids):
        raise HTTPException(
            status_code=422,
            detail="One or more accounts do not belong to this business.",
        )
    if any(acc.currency != currency for acc in accounts):
        raise HTTPException(
            status_code=422,
            detail="All journal accounts must use the entry currency.",
        )

    entry = JournalEntry(
        business_id=business_id,
        reference=reference[:80],
        description=description[:500],
        entry_date=effective_date,
        status="posted",
        currency=currency,
        source_type=source_type,
        source_id=source_id,
        reverses_entry_id=reverses_entry_id,
        created_by=user_id,
    )
    entry.lines = [
        JournalLine(
            account_id=line["account_id"],
            debit_minor=line.get("debit_minor", 0),
            credit_minor=line.get("credit_minor", 0),
            memo=(line.get("memo") or "")[:255],
        )
        for line in lines
    ]
    db.add(entry)
    db.flush()

    record_audit(
        db,
        business_id=business_id,
        actor_user_id=user_id,
        action="ledger.journal.posted",
        resource_type="journal_entry",
        resource_id=entry.id,
        detail=f"reference={entry.reference}; source={source_type}; amount_minor={debit_total}",
        resulting_state={"reference": entry.reference, "amount_minor": debit_total, "date": str(effective_date)},
    )
    enqueue_outbox(
        db,
        business_id=business_id,
        event_type="ledger.journal.posted",
        payload={"entry_id": entry.id, "amount_minor": debit_total, "source_type": source_type},
    )

    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def post_journal_entry(db: Session, business_id: str, user_id: str, payload) -> JournalEntry:
    """Backwards-compatible wrapper accepting a Pydantic or SimpleNamespace payload."""
    lines = [
        {
            "account_id": line.account_id,
            "debit_minor": line.debit_minor,
            "credit_minor": line.credit_minor,
            "memo": getattr(line, "memo", ""),
        }
        for line in payload.lines
    ]
    return post_balanced_entry(
        db,
        business_id=business_id,
        user_id=user_id,
        reference=payload.reference,
        description=payload.description,
        currency=payload.currency,
        lines=lines,
        entry_date=getattr(payload, "entry_date", None),
        source_type="manual_journal",
        commit=True,
    )


def reverse_journal_entry(
    db: Session,
    *,
    business_id: str,
    user_id: str,
    entry_id: str,
    reason: str,
    commit: bool = True,
) -> JournalEntry:
    """Immutable reversal: never deletes or edits a posted entry; posts exact mirror lines."""
    original = (
        db.query(JournalEntry)
        .filter(JournalEntry.id == entry_id, JournalEntry.business_id == business_id)
        .first()
    )
    if not original:
        raise HTTPException(status_code=404, detail="Journal entry not found.")
    if original.status == "reversed":
        raise HTTPException(status_code=409, detail="This entry has already been reversed.")
    if original.reverses_entry_id is not None:
        raise HTTPException(status_code=422, detail="A reversal entry cannot itself be reversed.")

    mirror_lines = [
        {
            "account_id": ln.account_id,
            "debit_minor": ln.credit_minor,
            "credit_minor": ln.debit_minor,
            "memo": f"Reversal: {ln.memo}"[:255],
        }
        for ln in original.lines
    ]
    reversal = post_balanced_entry(
        db,
        business_id=business_id,
        user_id=user_id,
        reference=f"REV-{original.reference}"[:80],
        description=f"Reversal of {original.reference}: {reason}"[:500],
        currency=original.currency,
        lines=mirror_lines,
        entry_date=datetime.now(timezone.utc).date(),
        source_type="reversal",
        source_id=original.id,
        reverses_entry_id=original.id,
        commit=False,
    )
    original.status = "reversed"
    original.reversed_by_entry_id = reversal.id
    original.reversal_reason = reason[:400]

    record_audit(
        db,
        business_id=business_id,
        actor_user_id=user_id,
        action="ledger.journal.reversed",
        resource_type="journal_entry",
        resource_id=original.id,
        detail=f"reversed_by={reversal.id}; reason={reason}",
        previous_state={"status": "posted"},
        resulting_state={"status": "reversed", "reversed_by_entry_id": reversal.id},
    )

    if commit:
        db.commit()
        db.refresh(reversal)
    return reversal


def post_opening_balances(
    db: Session,
    *,
    business: Business,
    user_id: str,
    balances: list[dict],
    as_of_date: date | None = None,
) -> JournalEntry | None:
    """Posts balanced opening balances against Owner Capital (3000)."""
    effective_date = as_of_date or datetime.now(timezone.utc).date()
    capital_acc = get_system_account(db, business.id, "3000")
    lines: list[dict] = []
    net_capital_credit = 0

    for item in balances:
        amt = int(item["amount_minor"])
        if amt <= 0:
            continue
        acc = (
            db.query(FinancialAccount)
            .filter(FinancialAccount.id == item["account_id"], FinancialAccount.business_id == business.id)
            .first()
        )
        if not acc:
            raise HTTPException(status_code=404, detail="Financial account not found.")
        if acc.id == capital_acc.id:
            continue
        acc.opening_balance_minor += amt
        if acc.normal_balance == "debit":
            lines.append({"account_id": acc.id, "debit_minor": amt, "credit_minor": 0, "memo": "Opening balance"})
            net_capital_credit += amt
        else:
            lines.append({"account_id": acc.id, "debit_minor": 0, "credit_minor": amt, "memo": "Opening balance"})
            net_capital_credit -= amt

    if not lines:
        business.opening_balances_configured = True
        db.commit()
        return None

    if net_capital_credit > 0:
        lines.append({
            "account_id": capital_acc.id,
            "debit_minor": 0,
            "credit_minor": net_capital_credit,
            "memo": "Opening Owner Capital",
        })
    elif net_capital_credit < 0:
        lines.append({
            "account_id": capital_acc.id,
            "debit_minor": abs(net_capital_credit),
            "credit_minor": 0,
            "memo": "Opening Owner Capital offset",
        })

    entry = post_balanced_entry(
        db,
        business_id=business.id,
        user_id=user_id,
        reference=f"OPEN-{effective_date.isoformat()}",
        description="Opening financial balances",
        currency=business.currency,
        lines=lines,
        entry_date=effective_date,
        source_type="opening_balance",
        commit=False,
    )
    business.opening_balances_configured = True
    db.commit()
    db.refresh(entry)
    return entry


def compute_account_balances(
    db: Session,
    business_id: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict]:
    """Computes exact normal-balance-aware balances for all accounts from immutable journal lines."""
    accounts = (
        db.query(FinancialAccount)
        .filter(FinancialAccount.business_id == business_id)
        .order_by(FinancialAccount.code.asc(), FinancialAccount.name.asc())
        .all()
    )

    q = (
        db.query(
            JournalLine.account_id,
            func.coalesce(func.sum(JournalLine.debit_minor), 0).label("debit_sum"),
            func.coalesce(func.sum(JournalLine.credit_minor), 0).label("credit_sum"),
        )
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .filter(JournalEntry.business_id == business_id)
    )
    if start_date:
        q = q.filter(JournalEntry.entry_date >= start_date)
    if end_date:
        q = q.filter(JournalEntry.entry_date <= end_date)
    q = q.group_by(JournalLine.account_id)

    sums = {row.account_id: (int(row.debit_sum), int(row.credit_sum)) for row in q.all()}

    results = []
    for acc in accounts:
        d_sum, c_sum = sums.get(acc.id, (0, 0))
        if acc.normal_balance == "debit":
            balance = d_sum - c_sum
        else:
            balance = c_sum - d_sum
        results.append({
            "account_id": acc.id,
            "code": acc.code,
            "name": acc.name,
            "category": acc.category,
            "normal_balance": acc.normal_balance,
            "account_type": acc.account_type,
            "is_payment_account": acc.is_payment_account,
            "provider_name": acc.provider_name,
            "account_ref": acc.account_ref,
            "currency": acc.currency,
            "debit_minor": d_sum,
            "credit_minor": c_sum,
            "balance_minor": balance,
        })
    return results


def get_single_account_balance(db: Session, business_id: str, account_id: str, up_to: date | None = None) -> int:
    acc = (
        db.query(FinancialAccount)
        .filter(FinancialAccount.id == account_id, FinancialAccount.business_id == business_id)
        .first()
    )
    if not acc:
        raise HTTPException(status_code=404, detail="Financial account not found.")
    q = (
        db.query(
            func.coalesce(func.sum(JournalLine.debit_minor), 0),
            func.coalesce(func.sum(JournalLine.credit_minor), 0),
        )
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .filter(JournalEntry.business_id == business_id, JournalLine.account_id == account_id)
    )
    if up_to:
        q = q.filter(JournalEntry.entry_date <= up_to)
    d_sum, c_sum = q.first()
    d_sum, c_sum = int(d_sum), int(c_sum)
    return (d_sum - c_sum) if acc.normal_balance == "debit" else (c_sum - d_sum)
