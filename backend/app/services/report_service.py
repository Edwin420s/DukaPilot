import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Business, BusinessTransaction, Reconciliation, ReportExport
from app.services.analytics_service import (
    get_credit_risk_analytics,
    get_dashboard_overview,
    get_profitability_analytics,
)
from app.services.audit_service import record_audit
from app.services.inventory_service import get_inventory_summary
from app.services.ledger_service import compute_account_balances
from app.services.reconciliation_service import serialize_reconciliation
from app.services.supplier_service import list_suppliers_with_balances


def _fmt(minor: int, currency: str) -> str:
    sign = "-" if minor < 0 else ""
    return f"{sign}{currency} {abs(minor) / 100:,.2f}"


def generate_report_data(
    db: Session,
    *,
    business: Business,
    report_type: str,
    period_start: date | None = None,
    period_end: date | None = None,
) -> dict:
    """100% deterministic financial report generation directly from accounting records."""
    today = datetime.now(timezone.utc).date()
    p_end = period_end or today
    p_start = period_start or (p_end - timedelta(days=29))
    curr = business.currency

    base_meta = {
        "report_type": report_type,
        "business_id": business.id,
        "business_name": business.name,
        "currency": curr,
        "period_start": p_start.isoformat(),
        "period_end": p_end.isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "deterministic_double_entry_ledger",
    }

    if report_type == "daily_cash":
        ov = get_dashboard_overview(db, business, period_start=p_start, period_end=p_end)
        fo = ov["financial_overview"]
        rows = [
            ["Opening Cash Balance", _fmt(fo["opening_cash_minor"], curr)],
            ["Cash & M-Pesa Received", _fmt(fo["cash_received_minor"], curr)],
            ["Cash Spent on Stock & Suppliers", _fmt(-fo["cash_spent_stock_minor"], curr)],
            ["Cash Spent on Operating Expenses", _fmt(-fo["cash_spent_expenses_minor"], curr)],
            ["Personal Withdrawals (Owner Drawings)", _fmt(-fo["personal_withdrawals_minor"], curr)],
            ["Closing Cash & M-Pesa Balance", _fmt(fo["closing_cash_minor"], curr)],
            ["Estimated Safe to Spend on Restocking", _fmt(fo["safe_to_spend_on_stock_minor"], curr)],
        ]
        return {
            **base_meta,
            "title": "Daily Cash Summary Report",
            "columns": ["Line Item", "Amount"],
            "rows": rows,
            "summary": fo,
        }

    if report_type == "income_statement":
        prof = get_profitability_analytics(db, business, period_start=p_start, period_end=p_end)
        rows = [
            ["Sales & Business Revenue", _fmt(prof["revenue_minor"], curr)],
            ["Less: Cost of Goods Sold (COGS)", _fmt(-prof["cogs_minor"], curr)],
            ["Gross Profit", _fmt(prof["gross_profit_minor"], curr)],
        ]
        for exp in prof["expense_breakdown"]:
            rows.append([f"  Operating Expense — {exp['account_name']}", _fmt(-exp["amount_minor"], curr)])
        rows.extend([
            ["Total Operating Expenses", _fmt(-prof["operating_expenses_minor"], curr)],
            ["Net Operating Profit / (Loss)", _fmt(prof["net_operating_result_minor"], curr)],
            ["Memo: Owner Personal Withdrawals (Equity, not Expense)", _fmt(prof["personal_withdrawals_minor"], curr)],
        ])
        return {
            **base_meta,
            "title": "Income Statement (Profit & Loss)",
            "columns": ["Category", "Amount"],
            "rows": rows,
            "summary": prof,
        }

    if report_type == "cash_flow":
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
        op_in = sum(t.amount_minor for t in txs if t.tx_type in ("cash_sale", "customer_payment", "other_income"))
        op_out = sum(
            t.amount_minor
            for t in txs
            if t.tx_type in ("expense", "supplier_payment")
            or (t.tx_type == "stock_purchase" and t.payment_method != "credit")
        )
        net_operating = op_in - op_out
        fin_in = sum(t.amount_minor for t in txs if t.tx_type == "owner_contribution")
        fin_out = sum(t.amount_minor for t in txs if t.tx_type == "owner_withdrawal")
        net_financing = fin_in - fin_out
        net_change = net_operating + net_financing

        rows = [
            ["Operating Cash Inflows (Sales & Debt Collections)", _fmt(op_in, curr)],
            ["Operating Cash Outflows (Stock, Suppliers & Expenses)", _fmt(-op_out, curr)],
            ["Net Cash from Operating Activities", _fmt(net_operating, curr)],
            ["Owner Contributions (Capital Added)", _fmt(fin_in, curr)],
            ["Owner Personal Withdrawals (Drawings)", _fmt(-fin_out, curr)],
            ["Net Cash from Financing / Owner Activity", _fmt(net_financing, curr)],
            ["Net Change in Cash for Period", _fmt(net_change, curr)],
        ]
        return {
            **base_meta,
            "title": "Cash-Flow Statement",
            "columns": ["Cash Flow Activity", "Amount"],
            "rows": rows,
            "summary": {
                "operating_inflows_minor": op_in,
                "operating_outflows_minor": op_out,
                "net_operating_minor": net_operating,
                "owner_contributions_minor": fin_in,
                "owner_withdrawals_minor": fin_out,
                "net_financing_minor": net_financing,
                "net_cash_change_minor": net_change,
            },
        }

    if report_type == "balance_sheet":
        cum = compute_account_balances(db, business.id, end_date=p_end)
        assets = [a for a in cum if a["category"] == "asset" and a["balance_minor"] != 0]
        liabilities = [a for a in cum if a["category"] == "liability" and a["balance_minor"] != 0]
        capital_accts = [a for a in cum if a["category"] == "equity" and a["account_type"] != "drawings" and a["balance_minor"] != 0]
        drawings_accts = [a for a in cum if a["account_type"] == "drawings" and a["balance_minor"] != 0]

        rev_total = sum(a["balance_minor"] for a in cum if a["category"] == "revenue")
        exp_total = sum(a["balance_minor"] for a in cum if a["category"] == "expense")
        retained_earnings = rev_total - exp_total

        total_assets = sum(a["balance_minor"] for a in assets)
        total_liabilities = sum(a["balance_minor"] for a in liabilities)
        total_capital = sum(a["balance_minor"] for a in capital_accts)
        total_drawings = sum(a["balance_minor"] for a in drawings_accts)
        total_equity = total_capital - total_drawings + retained_earnings
        total_l_plus_e = total_liabilities + total_equity

        rows = [["ASSETS", ""]]
        for a in assets:
            rows.append([f"  {a['code']} {a['name']}", _fmt(a["balance_minor"], curr)])
        rows.append(["Total Assets", _fmt(total_assets, curr)])
        rows.append(["LIABILITIES", ""])
        for a in liabilities:
            rows.append([f"  {a['code']} {a['name']}", _fmt(a["balance_minor"], curr)])
        rows.append(["Total Liabilities", _fmt(total_liabilities, curr)])
        rows.append(["OWNER EQUITY", ""])
        for a in capital_accts:
            rows.append([f"  {a['code']} {a['name']}", _fmt(a["balance_minor"], curr)])
        if total_drawings:
            rows.append(["  Less: Personal Withdrawals (Drawings)", _fmt(-total_drawings, curr)])
        rows.append(["  Retained Earnings (Net Profit to Date)", _fmt(retained_earnings, curr)])
        rows.append(["Total Equity", _fmt(total_equity, curr)])
        rows.append(["Total Liabilities + Equity", _fmt(total_l_plus_e, curr)])

        return {
            **base_meta,
            "title": f"Balance Sheet (As of {p_end.isoformat()})",
            "columns": ["Account", "Balance"],
            "rows": rows,
            "summary": {
                "total_assets_minor": total_assets,
                "total_liabilities_minor": total_liabilities,
                "total_equity_minor": total_equity,
                "retained_earnings_minor": retained_earnings,
                "total_liabilities_and_equity_minor": total_l_plus_e,
                "is_balanced": total_assets == total_l_plus_e,
            },
        }

