from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.entities import (
    Business,
    BusinessTransaction,
    CreditSale,
    Customer,
    Product,
    Reconciliation,
    SupplierInvoice,
)
from app.services.inventory_service import get_inventory_summary
from app.services.ledger_service import compute_account_balances


def compute_working_capital(db: Session, business: Business) -> dict:
    """
    Operational Available Working Capital (AWC) formula:
    AWC = AvailableCash + EligibleReceivables - ImmediateObligations - ProtectedReserves
    """
    today = datetime.now(timezone.utc).date()
    balances = compute_account_balances(db, business.id)

    payment_accounts = [b for b in balances if b["is_payment_account"]]
    available_cash = sum(b["balance_minor"] for b in payment_accounts)

    # Receivables: only current (non-overdue, non-disputed) receivables qualify at configured eligibility %
    open_sales = (
        db.query(CreditSale)
        .filter(
            CreditSale.business_id == business.id,
            CreditSale.status.in_(["unpaid", "partial", "disputed"]),
        )
        .all()
    )
    total_receivables = sum(max(s.total_minor - s.paid_minor, 0) for s in open_sales)
    current_receivables = sum(
        max(s.total_minor - s.paid_minor, 0)
        for s in open_sales
        if s.status in ("unpaid", "partial") and s.due_date >= today
    )
    overdue_receivables = max(total_receivables - current_receivables, 0)
    elig_pct = max(0, min(100, business.awc_receivable_eligibility_pct))
    eligible_receivables = (current_receivables * elig_pct) // 100

    # Immediate obligations: supplier invoices overdue or due within configured window
    payable_cutoff = today + timedelta(days=max(1, business.awc_payable_window_days))
    open_invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.business_id == business.id,
            SupplierInvoice.status.in_(["unpaid", "partial"]),
        )
        .all()
    )
    total_payables = sum(max(i.total_minor - i.paid_minor, 0) for i in open_invoices)
    immediate_obligations = sum(
        max(i.total_minor - i.paid_minor, 0)
        for i in open_invoices
        if i.due_date <= payable_cutoff
    )

    # Protected reserves: fixed reserve + % safety buffer of positive available cash
    pct_reserve = (max(available_cash, 0) * max(0, min(90, business.awc_protected_reserve_pct))) // 100
    protected_reserves = int(business.awc_protected_reserve_minor) + pct_reserve

    awc_minor = available_cash + eligible_receivables - immediate_obligations - protected_reserves

    return {
        "currency": business.currency,
        "available_cash_minor": available_cash,
        "total_receivables_minor": total_receivables,
        "current_receivables_minor": current_receivables,
        "overdue_receivables_minor": overdue_receivables,
        "eligible_receivables_minor": eligible_receivables,
        "total_payables_minor": total_payables,
        "immediate_obligations_minor": immediate_obligations,
        "protected_reserves_minor": protected_reserves,
        "available_working_capital_minor": awc_minor,
        "safe_to_spend_on_stock_minor": max(awc_minor, 0),
        "policy": {
            "receivable_eligibility_pct": elig_pct,
            "payable_window_days": business.awc_payable_window_days,
            "protected_reserve_minor": int(business.awc_protected_reserve_minor),
            "protected_reserve_pct": business.awc_protected_reserve_pct,
        },
        "formula_explanation": (
            f"Available Cash + ({elig_pct}% of non-overdue Customer Credit) "
            f"- Supplier Bills due within {business.awc_payable_window_days} days "
            f"- Protected Safety Reserve ({business.awc_protected_reserve_pct}% + fixed reserve)"
        ),
        "payment_accounts": payment_accounts,
    }


