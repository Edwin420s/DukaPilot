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

    if report_type == "trial_balance":
        cum = compute_account_balances(db, business.id, end_date=p_end)
        total_dr = 0
        total_cr = 0
        rows = []
        for a in cum:
            if a["debit_minor"] == 0 and a["credit_minor"] == 0:
                continue
            total_dr += a["debit_minor"]
            total_cr += a["credit_minor"]
            rows.append([a["code"], a["name"], a["category"].title(), _fmt(a["debit_minor"], curr), _fmt(a["credit_minor"], curr)])
        rows.append(["", "TOTAL", "", _fmt(total_dr, curr), _fmt(total_cr, curr)])
        return {
            **base_meta,
            "title": f"Trial Balance (As of {p_end.isoformat()})",
            "columns": ["Code", "Account", "Category", "Total Debits", "Total Credits"],
            "rows": rows,
            "summary": {
                "total_debits_minor": total_dr,
                "total_credits_minor": total_cr,
                "is_balanced": total_dr == total_cr,
            },
        }

    if report_type == "customer_debt":
        cr = get_credit_risk_analytics(db, business)
        rows = [
            [
                d["customer_name"],
                d["phone"] or "-",
                _fmt(d["outstanding_minor"], curr),
                _fmt(d["overdue_minor"], curr),
                f"{d['max_days_overdue']}d" if d["max_days_overdue"] > 0 else "On time",
                d["collection_priority"].title(),
            ]
            for d in cr["debtors"]
        ]
        return {
            **base_meta,
            "title": "Customer Debt & Receivables Report",
            "columns": ["Customer", "Phone", "Total Owed", "Overdue", "Days Overdue", "Priority"],
            "rows": rows,
            "summary": cr,
        }

    if report_type == "supplier_payable":
        sups = list_suppliers_with_balances(db, business.id)
        rows = [
            [
                s["name"],
                s["phone"] or "-",
                _fmt(s["total_billed_minor"], curr),
                _fmt(s["total_paid_minor"], curr),
                _fmt(s["outstanding_payable_minor"], curr),
                s["next_due_date"] or "-",
            ]
            for s in sups
        ]
        return {
            **base_meta,
            "title": "Supplier Payables Report",
            "columns": ["Supplier", "Phone", "Total Billed", "Paid", "Balance Owed", "Next Due Date"],
            "rows": rows,
            "summary": {
                "total_payables_minor": sum(s["outstanding_payable_minor"] for s in sups),
                "total_overdue_minor": sum(s["overdue_payable_minor"] for s in sups),
            },
        }

    if report_type == "inventory_valuation":
        inv = get_inventory_summary(db, business.id)
        rows = [
            [
                p["name"],
                p["sku"] or "-",
                f"{p['quantity_on_hand']} {p['unit']}",
                _fmt(p["purchase_cost_minor"], curr),
                _fmt(p["selling_price_minor"], curr),
                _fmt(p["stock_value_minor"], curr),
                "Low Stock" if p["is_low_stock"] else ("Slow Moving" if p["is_slow_moving"] else "Healthy"),
            ]
            for p in inv["products"]
        ]
        return {
            **base_meta,
            "title": "Inventory Valuation Report (Weighted Average Cost)",
            "columns": ["Product", "SKU", "On Hand", "Avg Cost", "Sell Price", "Stock Cost Value", "Status"],
            "rows": rows,
            "summary": {
                "total_units": inv["total_units"],
                "total_cost_value_minor": inv["total_cost_value_minor"],
                "total_retail_value_minor": inv["total_retail_value_minor"],
            },
        }

    if report_type == "expense_report":
        prof = get_profitability_analytics(db, business, period_start=p_start, period_end=p_end)
        rows = [[e["code"], e["account_name"], _fmt(e["amount_minor"], curr)] for e in prof["expense_breakdown"]]
        rows.append(["", "Total Shop Operating Expenses", _fmt(prof["operating_expenses_minor"], curr)])
        rows.append(["3100", "Separate: Personal Withdrawals (Owner Drawings)", _fmt(prof["personal_withdrawals_minor"], curr)])
        return {
            **base_meta,
            "title": "Business Expense Breakdown Report",
            "columns": ["Code", "Expense Category", "Amount"],
            "rows": rows,
            "summary": {
                "operating_expenses_minor": prof["operating_expenses_minor"],
                "personal_withdrawals_minor": prof["personal_withdrawals_minor"],
            },
        }

    if report_type == "product_profitability":
        prof = get_profitability_analytics(db, business, period_start=p_start, period_end=p_end)
        rows = [
            [
                p["product_name"],
                str(p["units_sold"]),
                _fmt(p["revenue_minor"], curr),
                _fmt(p["cogs_minor"], curr),
                _fmt(p["gross_profit_minor"], curr),
                f"{p['margin_pct']}%",
            ]
            for p in prof["product_profitability"]
        ]
        return {
            **base_meta,
            "title": "Product Profitability Report",
            "columns": ["Product", "Units Sold", "Revenue", "Cost of Goods", "Gross Profit", "Margin %"],
            "rows": rows,
            "summary": {"products_analyzed": len(rows)},
        }

    # reconciliation_report
    recons = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.business_id == business.id,
            Reconciliation.reconciliation_date >= p_start,
            Reconciliation.reconciliation_date <= p_end,
        )
        .order_by(Reconciliation.reconciliation_date.desc())
        .all()
    )
    ser = [serialize_reconciliation(db, r) for r in recons]
    rows = [
        [
            r["reconciliation_date"],
            r["account_name"],
            _fmt(r["expected_balance_minor"], curr),
            _fmt(r["counted_balance_minor"], curr),
            _fmt(r["variance_minor"], curr),
            r["status"].title(),
            r["notes"] or "-",
        ]
        for r in ser
    ]
    return {
        **base_meta,
        "title": "Cash & Account Reconciliation Report",
        "columns": ["Date", "Account", "Expected", "Counted", "Difference", "Status", "Notes"],
        "rows": rows,
        "summary": {
            "sessions_count": len(ser),
            "total_variance_minor": sum(r["variance_minor"] for r in ser),
        },
    }


def render_csv_bytes(report: dict) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([report["title"]])
    writer.writerow([f"Business: {report['business_name']}", f"Period: {report['period_start']} to {report['period_end']}", f"Currency: {report['currency']}"])
    writer.writerow([])
    writer.writerow(report["columns"])
    for row in report["rows"]:
        writer.writerow(row)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def render_xlsx_bytes(report: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = report["report_type"][:31]
    ws.append([report["title"]])
    ws["A1"].font = Font(bold=True, size=14, color="17211D")
    ws.append([f"Business: {report['business_name']}", f"Period: {report['period_start']} to {report['period_end']}", f"Currency: {report['currency']}"])
    ws.append([])
    ws.append(report["columns"])
    header_fill = PatternFill(start_color="245B45", end_color="245B45", fill_type="solid")
    for cell in ws[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
    for row in report["rows"]:
        ws.append(row)
    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=12)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 42)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def render_pdf_bytes(report: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("DPTitle", parent=styles["Heading1"], textColor=colors.HexColor("#17211D"), fontSize=16, spaceAfter=4)
    meta_style = ParagraphStyle("DPMeta", parent=styles["Normal"], textColor=colors.HexColor("#52605A"), fontSize=9, spaceAfter=12)
    foot_style = ParagraphStyle("DPFoot", parent=styles["Normal"], textColor=colors.HexColor("#6B7280"), fontSize=8, spaceBefore=14)

    story = [
        Paragraph(f"DukaPilot — {report['title']}", title_style),
        Paragraph(
            f"<b>{report['business_name']}</b> &nbsp;|&nbsp; Period: {report['period_start']} to {report['period_end']} &nbsp;|&nbsp; Currency: {report['currency']}",
            meta_style,
        ),
    ]

    table_data = [report["columns"]] + (report["rows"] if report["rows"] else [["No recorded entries for this period"] + [""] * (len(report["columns"]) - 1)])
    t = Table(table_data, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#245B45")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F7F4")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D6DBD7")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(t)
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        f"Generated directly from verified double-entry accounting records on {report['generated_at'][:19]} UTC. DukaPilot Financial Control Platform.",
        foot_style,
    ))
    doc.build(story)
    return buf.getvalue()


def create_and_store_report_export(
    db: Session,
    *,
    business: Business,
    user_id: str,
    report_type: str,
    export_format: str,
    period_start: date | None,
    period_end: date | None,
) -> tuple[ReportExport, dict]:
    today = datetime.now(timezone.utc).date()
    p_end = period_end or today
    p_start = period_start or (p_end - timedelta(days=29))

    report_data = generate_report_data(db, business=business, report_type=report_type, period_start=p_start, period_end=p_end)

    ext = export_format
    storage_key = f"reports/{business.id}/{report_type}_{uuid.uuid4().hex[:10]}.{ext}"
    full_path = settings.storage_path / storage_key
    full_path.parent.mkdir(parents=True, exist_ok=True)

    if export_format == "csv":
        full_path.write_bytes(render_csv_bytes(report_data))
    elif export_format == "xlsx":
        full_path.write_bytes(render_xlsx_bytes(report_data))
    elif export_format == "pdf":
        full_path.write_bytes(render_pdf_bytes(report_data))
    else:
        import json
        full_path.write_text(json.dumps(report_data, indent=2, default=str), encoding="utf-8")

    exp = ReportExport(
        business_id=business.id,
        report_type=report_type,
        export_format=export_format,
        period_start=p_start,
        period_end=p_end,
        status="completed",
        storage_key=storage_key,
        requested_by=user_id,
    )
    db.add(exp)
    db.flush()
    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="report.exported",
        resource_type="report_export",
        resource_id=exp.id,
        detail=f"type={report_type}; format={export_format}",
    )
    db.commit()
    db.refresh(exp)
    return exp, report_data
