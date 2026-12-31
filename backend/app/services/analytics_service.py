from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.entities import (
    Business,
    BusinessTransaction,
    CreditSale,
    Customer,
    Product,
    Reconciliation,
    Supplier,
    SupplierInvoice,
)
from app.services.inventory_service import get_inventory_summary
from app.services.ledger_service import compute_account_balances


def compute_working_capital(db: Session, business: Business) -> dict:
    """
    Operational Available Working Capital (AWC) formula:
    AWC = AvailableCash + EligibleReceivables - ImmediateObligations - ProtectedReserves

    Returns an itemized, plain-language breakdown so shopkeepers never mistake
    AWC for physical cash on hand and can inspect every receivable bucket,
    included supplier bill, and protected reserve rule.
    """
    today = datetime.now(timezone.utc).date()
    balances = compute_account_balances(db, business.id)

    payment_accounts = [b for b in balances if b["is_payment_account"]]
    available_cash = sum(b["balance_minor"] for b in payment_accounts)

    # Receivables: ONLY non-overdue, non-disputed receivables qualify at configured eligibility %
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
    disputed_receivables = sum(
        max(s.total_minor - s.paid_minor, 0)
        for s in open_sales
        if s.status == "disputed"
    )
    overdue_only_receivables = sum(
        max(s.total_minor - s.paid_minor, 0)
        for s in open_sales
        if s.status in ("unpaid", "partial") and s.due_date < today
    )
    overdue_receivables = overdue_only_receivables + disputed_receivables
    elig_pct = max(0, min(100, business.awc_receivable_eligibility_pct))
    eligible_receivables = (current_receivables * elig_pct) // 100
    excluded_receivables = max(total_receivables - eligible_receivables, 0)

    # Immediate obligations: supplier invoices overdue or due within configured window
    payable_cutoff = today + timedelta(days=max(1, business.awc_payable_window_days))
    open_invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.business_id == business.id,
            SupplierInvoice.status.in_(["unpaid", "partial"]),
        )
        .order_by(SupplierInvoice.due_date.asc())
        .all()
    )
    supplier_ids = list({i.supplier_id for i in open_invoices if i.supplier_id})
    supplier_names: dict[str, str] = {}
    if supplier_ids:
        suppliers = (
            db.query(Supplier.id, Supplier.name)
            .filter(Supplier.business_id == business.id, Supplier.id.in_(supplier_ids))
            .all()
        )
        supplier_names = {sid: sname for sid, sname in suppliers}

    total_payables = 0
    immediate_obligations = 0
    later_obligations = 0
    later_obligations_count = 0
    included_obligations = []

    for inv in open_invoices:
        unpaid = max(inv.total_minor - inv.paid_minor, 0)
        if unpaid <= 0:
            continue
        total_payables += unpaid
        if inv.due_date <= payable_cutoff:
            immediate_obligations += unpaid
            included_obligations.append(
                {
                    "invoice_id": inv.id,
                    "invoice_number": inv.invoice_number,
                    "supplier_name": supplier_names.get(inv.supplier_id, "Supplier"),
                    "due_date": inv.due_date.isoformat(),
                    "unpaid_minor": unpaid,
                    "is_overdue": inv.due_date < today,
                }
            )
        else:
            later_obligations += unpaid
            later_obligations_count += 1

    # Protected reserves: fixed reserve + % safety buffer of positive available cash
    fixed_reserve = int(business.awc_protected_reserve_minor)
    pct_reserve = (max(available_cash, 0) * max(0, min(90, business.awc_protected_reserve_pct))) // 100
    protected_reserves = fixed_reserve + pct_reserve

    awc_minor = available_cash + eligible_receivables - immediate_obligations - protected_reserves

    return {
        "currency": business.currency,
        "available_cash_minor": available_cash,
        "total_receivables_minor": total_receivables,
        "current_receivables_minor": current_receivables,
        "overdue_receivables_minor": overdue_receivables,
        "overdue_only_receivables_minor": overdue_only_receivables,
        "disputed_receivables_minor": disputed_receivables,
        "eligible_receivables_minor": eligible_receivables,
        "excluded_receivables_minor": excluded_receivables,
        "total_payables_minor": total_payables,
        "immediate_obligations_minor": immediate_obligations,
        "later_obligations_minor": later_obligations,
        "later_obligations_count": later_obligations_count,
        "included_obligations": included_obligations,
        "fixed_reserve_minor": fixed_reserve,
        "pct_reserve_minor": pct_reserve,
        "protected_reserves_minor": protected_reserves,
        "available_working_capital_minor": awc_minor,
        "safe_to_spend_on_stock_minor": max(awc_minor, 0),
        "policy": {
            "receivable_eligibility_pct": elig_pct,
            "payable_window_days": business.awc_payable_window_days,
            "protected_reserve_minor": fixed_reserve,
            "protected_reserve_pct": business.awc_protected_reserve_pct,
        },
        "not_physical_cash_notice": (
            "Estimated safe restocking budget — not extra cash in your till. "
            "Actual money you hold right now is Cash & M-Pesa only; overdue and disputed customer debts count at 0%."
        ),
        "formula_explanation": (
            f"Available Cash + ({elig_pct}% of non-overdue, non-disputed Customer Credit) "
            f"- {len(included_obligations)} Supplier Bill(s) due within {business.awc_payable_window_days} days "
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

    warnings = []
    if not business.opening_balances_configured:
        warnings.append("Opening cash balances have not been confirmed yet — cash totals reflect recorded transactions only.")
    if unreconciled_names:
        warnings.append(f"Accounts awaiting a recent cash count check: {', '.join(unreconciled_names)}.")

    completeness_level = "reconciled" if not warnings else ("partial" if business.opening_balances_configured or last_recons else "initial")

    return {
        "business_id": business.id,
        "business_name": business.name,
        "is_demo": business.is_demo,
        "currency": business.currency,
        "period": {"start": p_start.isoformat(), "end": p_end.isoformat()},
        "last_synced_at": datetime.now(timezone.utc).isoformat(),
        "data_completeness": {
            "level": completeness_level,
            "opening_balances_configured": business.opening_balances_configured,
            "last_reconciliation_at": last_recon_at,
            "unreconciled_accounts": unreconciled_names,
            "warnings": warnings,
        },
        "today": {
            "date": today.isoformat(),
            "money_received_minor": today_received,
            "money_spent_minor": today_spent,
            "personal_withdrawals_minor": today_withdrawn,
            "net_cash_movement_minor": today_received - today_spent - today_withdrawn,
            "transactions_count": len(today_txs),
        },
        "financial_overview": {
            "opening_cash_minor": opening_cash,
            "cash_received_minor": cash_received,
            "cash_spent_minor": cash_spent,
            "cash_spent_stock_minor": cash_spent_stock,
            "cash_spent_expenses_minor": cash_spent_expenses,
            "personal_withdrawals_minor": cash_withdrawn,
            "owner_contributions_minor": owner_contributions,
            "closing_cash_minor": closing_cash,
            "outstanding_receivables_minor": wc["total_receivables_minor"],
            "overdue_receivables_minor": wc["overdue_receivables_minor"],
            "outstanding_payables_minor": wc["total_payables_minor"],
            "immediate_obligations_minor": wc["immediate_obligations_minor"],
            "available_working_capital_minor": wc["available_working_capital_minor"],
            "safe_to_spend_on_stock_minor": wc["safe_to_spend_on_stock_minor"],
            "payment_accounts": payment_accounts,
        },
        "performance_overview": {
            "sales_revenue_minor": sales_revenue,
            "other_income_minor": other_income,
            "total_revenue_minor": total_revenue,
            "cogs_minor": cogs,
            "gross_profit_minor": gross_profit,
            "gross_margin_pct": round((gross_profit / total_revenue) * 100, 1) if total_revenue > 0 else 0.0,
            "operating_expenses_minor": operating_expenses,
            "net_operating_result_minor": net_operating_result,
            "net_margin_pct": round((net_operating_result / total_revenue) * 100, 1) if total_revenue > 0 else 0.0,
            "personal_withdrawals_minor": personal_withdrawals,
            "note": "Personal withdrawals are tracked separately from business expenses so your true shop profit stays accurate.",
        },
        "operational_overview": {
            "inventory_value_minor": inv_summary["total_cost_value_minor"],
            "inventory_retail_value_minor": inv_summary["total_retail_value_minor"],
            "product_count": inv_summary["product_count"],
            "low_stock_count": inv_summary["low_stock_count"],
            "slow_moving_count": inv_summary["slow_moving_count"],
            "slow_moving_capital_minor": inv_summary["slow_moving_capital_minor"],
            "low_stock_items": inv_summary["low_stock_items"][:6],
            "slow_moving_items": inv_summary["slow_moving_items"][:6],
        },
        "working_capital": wc,
        "account_net_movements": [
            {"account_id": b["account_id"], "account_name": b["name"], "net_minor": b["balance_minor"]}
            for b in payment_accounts
        ],
    }


def get_cash_flow_trends(db: Session, business: Business, days: int = 14) -> dict:
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=max(days - 1, 1))
    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_date >= start,
            BusinessTransaction.tx_date <= today,
        )
        .all()
    )

    buckets: dict[str, dict] = {}
    for i in range(days):
        d = start + timedelta(days=i)
        key = d.isoformat()
        buckets[key] = {
            "date": key,
            "label": d.strftime("%d %b"),
            "inflow_minor": 0,
            "outflow_minor": 0,
            "withdrawals_minor": 0,
            "net_minor": 0,
            "sales_minor": 0,
        }

    for t in txs:
        key = t.tx_date.isoformat()
        if key not in buckets:
            continue
        b = buckets[key]
        if t.tx_type in ("cash_sale", "customer_payment", "other_income", "owner_contribution"):
            b["inflow_minor"] += t.amount_minor
        if t.tx_type in ("cash_sale", "credit_sale"):
            b["sales_minor"] += t.amount_minor
        if t.tx_type in ("expense", "supplier_payment") or (t.tx_type == "stock_purchase" and t.payment_method != "credit"):
            b["outflow_minor"] += t.amount_minor
        if t.tx_type == "owner_withdrawal":
            b["withdrawals_minor"] += t.amount_minor

    series = []
    for b in buckets.values():
        b["net_minor"] = b["inflow_minor"] - b["outflow_minor"] - b["withdrawals_minor"]
        series.append(b)

    return {
        "currency": business.currency,
        "days": days,
        "series": series,
        "totals": {
            "inflow_minor": sum(x["inflow_minor"] for x in series),
            "outflow_minor": sum(x["outflow_minor"] for x in series),
            "withdrawals_minor": sum(x["withdrawals_minor"] for x in series),
            "net_minor": sum(x["net_minor"] for x in series),
            "sales_minor": sum(x["sales_minor"] for x in series),
        },
    }


def get_profitability_analytics(
    db: Session,
    business: Business,
    *,
    period_start: date | None = None,
    period_end: date | None = None,
) -> dict:
    today = datetime.now(timezone.utc).date()
    p_end = period_end or today
    p_start = period_start or (p_end - timedelta(days=29))

    period_balances = compute_account_balances(db, business.id, start_date=p_start, end_date=p_end)
    revenue = sum(b["balance_minor"] for b in period_balances if b["category"] == "revenue")
    cogs = sum(b["balance_minor"] for b in period_balances if b["account_type"] == "cogs")
    gross_profit = revenue - cogs

    expense_breakdown = [
        {"account_name": b["name"], "code": b["code"], "amount_minor": b["balance_minor"]}
        for b in period_balances
        if b["account_type"] in ("operating_expense", "adjustment") and b["balance_minor"] != 0
    ]
    expense_breakdown.sort(key=lambda x: x["amount_minor"], reverse=True)
    total_expenses = sum(x["amount_minor"] for x in expense_breakdown)
    net_operating_result = gross_profit - total_expenses
    personal_withdrawals = sum(b["balance_minor"] for b in period_balances if b["account_type"] == "drawings")

    # Product profitability from recorded sales transactions + product cost
    prod_txs = (
        db.query(BusinessTransaction, Product)
        .join(Product, Product.id == BusinessTransaction.product_id)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_type.in_(["cash_sale", "credit_sale"]),
            BusinessTransaction.tx_date >= p_start,
            BusinessTransaction.tx_date <= p_end,
        )
        .all()
    )
    by_prod: dict[str, dict] = {}
    for tx, prod in prod_txs:
        qty = tx.quantity or 1
        est_cost = qty * prod.purchase_cost_minor
        rec = by_prod.setdefault(
            prod.id,
            {
                "product_id": prod.id,
                "product_name": prod.name,
                "category": prod.category,
                "units_sold": 0,
                "revenue_minor": 0,
                "cogs_minor": 0,
                "gross_profit_minor": 0,
            },
        )
        rec["units_sold"] += qty
        rec["revenue_minor"] += tx.amount_minor
        rec["cogs_minor"] += est_cost
        rec["gross_profit_minor"] = rec["revenue_minor"] - rec["cogs_minor"]

    product_margins = []
    for rec in by_prod.values():
        rev = rec["revenue_minor"]
        rec["margin_pct"] = round((rec["gross_profit_minor"] / rev) * 100, 1) if rev > 0 else 0.0
        product_margins.append(rec)
    product_margins.sort(key=lambda x: x["gross_profit_minor"], reverse=True)

    return {
        "currency": business.currency,
        "period": {"start": p_start.isoformat(), "end": p_end.isoformat()},
        "revenue_minor": revenue,
        "cogs_minor": cogs,
        "gross_profit_minor": gross_profit,
        "gross_margin_pct": round((gross_profit / revenue) * 100, 1) if revenue > 0 else 0.0,
        "operating_expenses_minor": total_expenses,
        "net_operating_result_minor": net_operating_result,
        "net_margin_pct": round((net_operating_result / revenue) * 100, 1) if revenue > 0 else 0.0,
        "personal_withdrawals_minor": personal_withdrawals,
        "expense_breakdown": expense_breakdown,
        "product_profitability": product_margins,
    }


def get_credit_risk_analytics(db: Session, business: Business) -> dict:
    today = datetime.now(timezone.utc).date()
    rows = (
        db.query(CreditSale, Customer)
        .join(Customer, Customer.id == CreditSale.customer_id)
        .filter(
            CreditSale.business_id == business.id,
            CreditSale.status.in_(["unpaid", "partial", "disputed"]),
        )
        .all()
    )

    aging = {"current": 0, "overdue_1_7": 0, "overdue_8_30": 0, "overdue_31_plus": 0}
    by_customer: dict[str, dict] = {}
    total_outstanding = 0

    for cs, cust in rows:
        bal = max(cs.total_minor - cs.paid_minor, 0)
        if bal <= 0:
            continue
        total_outstanding += bal
        days_overdue = (today - cs.due_date).days
        if days_overdue <= 0:
            aging["current"] += bal
        elif days_overdue <= 7:
            aging["overdue_1_7"] += bal
        elif days_overdue <= 30:
            aging["overdue_8_30"] += bal
        else:
            aging["overdue_31_plus"] += bal

        c_rec = by_customer.setdefault(
            cust.id,
            {
                "customer_id": cust.id,
                "customer_name": cust.name,
                "phone": cust.phone,
                "outstanding_minor": 0,
                "overdue_minor": 0,
                "max_days_overdue": 0,
                "open_invoices": 0,
                "has_dispute": False,
            },
        )
        c_rec["outstanding_minor"] += bal
        c_rec["open_invoices"] += 1
        if days_overdue > 0:
            c_rec["overdue_minor"] += bal
            c_rec["max_days_overdue"] = max(c_rec["max_days_overdue"], days_overdue)
        if cs.status == "disputed":
            c_rec["has_dispute"] = True

    debtors = []
    for c_rec in by_customer.values():
        share = round((c_rec["outstanding_minor"] / total_outstanding) * 100, 1) if total_outstanding > 0 else 0.0
        c_rec["share_of_receivables_pct"] = share
        if c_rec["max_days_overdue"] > 14 or share >= 35:
            c_rec["collection_priority"] = "high"
            c_rec["explanation"] = (
                f"Overdue by {c_rec['max_days_overdue']} day(s) and represents {share}% of all unpaid customer credit."
                if c_rec["max_days_overdue"] > 0
                else f"Large concentration: represents {share}% of all unpaid customer credit."
            )
        elif c_rec["max_days_overdue"] > 0:
            c_rec["collection_priority"] = "medium"
            c_rec["explanation"] = f"Payment is {c_rec['max_days_overdue']} day(s) past due date — send a friendly reminder."
        else:
            c_rec["collection_priority"] = "low"
            c_rec["explanation"] = "Currently within agreed due date."
        debtors.append(c_rec)

    debtors.sort(key=lambda x: (x["overdue_minor"], x["outstanding_minor"]), reverse=True)

    return {
        "currency": business.currency,
        "total_outstanding_minor": total_outstanding,
        "total_overdue_minor": aging["overdue_1_7"] + aging["overdue_8_30"] + aging["overdue_31_plus"],
        "aging_buckets_minor": aging,
        "top_debtor_concentration_pct": debtors[0]["share_of_receivables_pct"] if debtors else 0.0,
        "debtors": debtors,
        "policy_note": "Credit risk indicators explain overdue balances and concentration to help prioritize follow-ups. They never automatically block or deny customers.",
    }
