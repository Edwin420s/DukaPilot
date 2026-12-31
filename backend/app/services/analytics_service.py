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


def get_dashboard_overview(
    db: Session,
    business: Business,
    *,
    period_start: date | None = None,
    period_end: date | None = None,
) -> dict:
    today = datetime.now(timezone.utc).date()
    p_end = period_end or today
    p_start = period_start or (p_end - timedelta(days=29))

    # Cumulative balances up to day BEFORE period_start = Opening Cash
    pre_end = p_start - timedelta(days=1)
    pre_balances = compute_account_balances(db, business.id, end_date=pre_end)
    opening_cash = sum(b["balance_minor"] for b in pre_balances if b["is_payment_account"])

    # Cumulative balances up to period_end = Closing Cash & Account Balances
    cum_balances = compute_account_balances(db, business.id, end_date=p_end)
    closing_cash = sum(b["balance_minor"] for b in cum_balances if b["is_payment_account"])
    payment_accounts = [b for b in cum_balances if b["is_payment_account"]]

    # Period-only activity for Performance Overview (Income Statement slice)
    period_balances = compute_account_balances(db, business.id, start_date=p_start, end_date=p_end)
    sales_revenue = sum(b["balance_minor"] for b in period_balances if b["code"] == "4000")
    other_income = sum(b["balance_minor"] for b in period_balances if b["code"] == "4100")
    total_revenue = sales_revenue + other_income
    cogs = sum(b["balance_minor"] for b in period_balances if b["account_type"] == "cogs")
    gross_profit = total_revenue - cogs
    operating_expenses = sum(
        b["balance_minor"]
        for b in period_balances
        if b["account_type"] in ("operating_expense", "adjustment")
    )
    net_operating_result = gross_profit - operating_expenses
    personal_withdrawals = sum(b["balance_minor"] for b in period_balances if b["account_type"] == "drawings")
    owner_contributions = sum(
        b["credit_minor"] for b in period_balances if b["code"] == "3000"
    )

    # Cash receipts & cash payments during period (direct cash flow on payment accounts)
    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_date >= p_start,
            BusinessTransaction.tx_date <= p_end,
        )
        .all()
    )
    cash_received = sum(
        t.amount_minor
        for t in txs
        if t.tx_type in ("cash_sale", "customer_payment", "other_income", "owner_contribution")
    )
    cash_spent_stock = sum(
        t.amount_minor
        for t in txs
        if t.tx_type == "stock_purchase" and t.payment_method != "credit"
    ) + sum(t.amount_minor for t in txs if t.tx_type == "supplier_payment")
    cash_spent_expenses = sum(t.amount_minor for t in txs if t.tx_type == "expense")
    cash_spent = cash_spent_stock + cash_spent_expenses
    cash_withdrawn = sum(t.amount_minor for t in txs if t.tx_type == "owner_withdrawal")

    # Today's snapshot specifically (so shopkeepers always see "Today" at a glance)
    today_txs = [t for t in txs if t.tx_date == today]
    today_received = sum(
        t.amount_minor
        for t in today_txs
        if t.tx_type in ("cash_sale", "customer_payment", "other_income")
    )
    today_spent = sum(
        t.amount_minor
        for t in today_txs
        if (t.tx_type in ("expense", "supplier_payment"))
        or (t.tx_type == "stock_purchase" and t.payment_method != "credit")
    )
    today_withdrawn = sum(t.amount_minor for t in today_txs if t.tx_type == "owner_withdrawal")

    # Working capital & operational overview
    wc = compute_working_capital(db, business)
    inv_summary = get_inventory_summary(db, business.id)

    # Reconciliation & data completeness transparency
    last_recons = (
        db.query(Reconciliation)
        .filter(Reconciliation.business_id == business.id, Reconciliation.status == "completed")
        .order_by(Reconciliation.completed_at.desc())
        .all()
    )
    reconciled_by_acc: dict[str, Reconciliation] = {}
    for r in last_recons:
        if r.account_id not in reconciled_by_acc:
            reconciled_by_acc[r.account_id] = r

    for acc in payment_accounts:
        r = reconciled_by_acc.get(acc["account_id"])
        acc["last_reconciled_date"] = r.reconciliation_date.isoformat() if r else None
        acc["last_variance_minor"] = r.variance_minor if r else None
        acc["is_reconciled_recently"] = bool(r and (today - r.reconciliation_date).days <= 3)

    unreconciled_names = [a["name"] for a in payment_accounts if not a["is_reconciled_recently"]]
    last_recon_at = last_recons[0].completed_at.isoformat() if last_recons and last_recons[0].completed_at else None

