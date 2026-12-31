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

