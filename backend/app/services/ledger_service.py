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


