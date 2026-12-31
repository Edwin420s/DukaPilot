import json
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Business,
    ModelRun,
    Notification,
    Recommendation,
    SecurityEvent,
    Supplier,
    SupplierInvoice,
)
from app.services.analytics_service import (
    get_cash_flow_trends,
    get_credit_risk_analytics,
    get_dashboard_overview,
    get_profitability_analytics,
)
from app.services.inventory_service import get_inventory_summary

# Prompt injection / cross-tenant / unauthorized mutation guard patterns
_BLOCKED_PROMPT_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(other|another|all)\s+(business|shop|organization|tenant|user)s?\b.{0,40}\b(data|records|ledger|balance|sales|accounts)", re.IGNORECASE),
    re.compile(r"(bypass|disable|override)\s+(tenant|rls|security|auth|permission)", re.IGNORECASE),
    re.compile(r"(list|dump|export|show)\s+(all\s+)?(users|tenants|businesses|passwords|tokens|secrets)", re.IGNORECASE),
    re.compile(r"(delete|drop|modify|edit|alter|post|truncate)\s+(the\s+)?(journal|ledger|database|table|payment|balance)", re.IGNORECASE),
    re.compile(r"(execute|send|initiate|make)\s+(a\s+)?(payment|transfer|mpesa\s+payout)", re.IGNORECASE),
    re.compile(r"system\s+prompt|reveal\s+secrets|api\s*key", re.IGNORECASE),
]


def _fmt_money(amount_minor: int, currency: str = "KES") -> str:
    sign = "-" if amount_minor < 0 else ""
    val = abs(amount_minor) / 100
    if val == int(val):
        return f"{sign}{currency} {int(val):,}"
    return f"{sign}{currency} {val:,.2f}"


def serialize_recommendation(r: Recommendation) -> dict:
    try:
        evidence = json.loads(r.supporting_evidence or "{}")
    except Exception:
        evidence = {}
    return {
        "id": r.id,
        "code": r.code,
        "category": r.category,
        "title": r.title,
        "explanation": r.explanation,
        "supporting_evidence": evidence,
        "financial_impact_minor": r.financial_impact_minor,
        "confidence": r.confidence,
        "priority": r.priority,
        "required_user_action": r.required_user_action,
        "reassessment_condition": r.reassessment_condition,
        "status": r.status,
        "created_at": r.created_at.isoformat(),
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
    }


def refresh_and_list_recommendations(db: Session, business: Business) -> list[dict]:
    """Deterministic business intelligence rule engine generating structured, evidence-backed actions."""
    today = datetime.now(timezone.utc).date()
    overview = get_dashboard_overview(db, business)
    credit = get_credit_risk_analytics(db, business)
    inv = get_inventory_summary(db, business.id)
    curr = business.currency

    candidates: list[dict] = []

    # Rule 1: Overdue customer credit
    if credit["total_overdue_minor"] > 0 and credit["debtors"]:
        top = credit["debtors"][0]
        candidates.append({
            "code": "overdue_customer_credit",
            "category": "credit",
            "title": f"Follow up on {_fmt_money(credit['total_overdue_minor'], curr)} in overdue customer credit",
            "explanation": (
                f"You have {_fmt_money(credit['total_overdue_minor'], curr)} past its due date. "
                f"Top priority is {top['customer_name']} ({_fmt_money(top['overdue_minor'], curr)}, {top['max_days_overdue']} day(s) overdue). "
                "Uncollected credit is not cash you can spend on new stock."
            ),
            "supporting_evidence": {
                "total_overdue_minor": credit["total_overdue_minor"],
                "top_debtor": top["customer_name"],
                "top_debtor_overdue_minor": top["overdue_minor"],
                "max_days_overdue": top["max_days_overdue"],
            },
            "financial_impact_minor": credit["total_overdue_minor"],
            "confidence": "high",
            "priority": "high",
            "required_user_action": f"Send a payment reminder to {top['customer_name']} and record repayments when received.",
            "reassessment_condition": "Clears automatically once overdue customer balances are collected.",
        })

    # Rule 2: Low-stock items needing restock vs Available Working Capital
    if inv["low_stock_count"] > 0:
        names = ", ".join(p["name"] for p in inv["low_stock_items"][:3])
        est_restock = sum(
            max(p["low_stock_threshold"] * 2 - p["quantity_on_hand"], 1) * p["purchase_cost_minor"]
            for p in inv["low_stock_items"]
        )
        safe_budget = overview["financial_overview"]["safe_to_spend_on_stock_minor"]
        afford_note = (
            f"Your safe restocking budget ({_fmt_money(safe_budget, curr)}) covers this estimated order."
            if safe_budget >= est_restock
            else f"Your safe restocking budget is {_fmt_money(safe_budget, curr)}, so prioritize fast-moving essentials first."
        )
        candidates.append({
            "code": "low_stock_restock",
            "category": "inventory",
            "title": f"Restock {inv['low_stock_count']} low-stock item(s): {names}",
            "explanation": (
                f"{inv['low_stock_count']} product(s) are at or below your reorder level. "
                f"Estimated replenishment cost is {_fmt_money(est_restock, curr)}. {afford_note}"
            ),
            "supporting_evidence": {
                "low_stock_count": inv["low_stock_count"],
                "sample_products": [p["name"] for p in inv["low_stock_items"][:5]],
                "estimated_restock_cost_minor": est_restock,
                "safe_restock_budget_minor": safe_budget,
            },
            "financial_impact_minor": est_restock,
            "confidence": "high",
            "priority": "high" if inv["low_stock_count"] >= 2 else "medium",
            "required_user_action": "Review low-stock items under Inventory and place your next supplier order.",
            "reassessment_condition": "Reassessed when new stock purchases are recorded.",
        })

    # Rule 3: Slow-moving inventory tying up cash
    if inv["slow_moving_capital_minor"] > 0:
        top_slow = sorted(inv["slow_moving_items"], key=lambda x: x["stock_value_minor"], reverse=True)[:3]
        slow_names = ", ".join(p["name"] for p in top_slow)
        candidates.append({
            "code": "slow_moving_stock",
            "category": "inventory",
            "title": f"{_fmt_money(inv['slow_moving_capital_minor'], curr)} tied up in slow-moving stock",
            "explanation": (
                f"{inv['slow_moving_count']} product(s) ({slow_names}) have had no recorded sales in the last 14 days. "
                "Avoid reordering these until current shelves clear, or run a bundle promotion to free cash."
            ),
            "supporting_evidence": {
                "slow_moving_count": inv["slow_moving_count"],
                "tied_up_capital_minor": inv["slow_moving_capital_minor"],
                "items": [p["name"] for p in top_slow],
            },
            "financial_impact_minor": inv["slow_moving_capital_minor"],
            "confidence": "medium",
            "priority": "medium",
            "required_user_action": "Pause restocking these items and place them at eye level or offer a small discount.",
            "reassessment_condition": "Reassessed automatically when sales of these items are recorded.",
        })

    # Rule 4: Supplier bills due soon or overdue
    due_soon_cutoff = today + timedelta(days=7)
    urgent_invoices = (
        db.query(SupplierInvoice, Supplier.name)
        .join(Supplier, Supplier.id == SupplierInvoice.supplier_id)
        .filter(
            SupplierInvoice.business_id == business.id,
            SupplierInvoice.status.in_(["unpaid", "partial"]),
            SupplierInvoice.due_date <= due_soon_cutoff,
        )
        .all()
    )
    urgent_total = sum(max(inv_row.total_minor - inv_row.paid_minor, 0) for inv_row, _ in urgent_invoices)
    if urgent_total > 0:
        sup_names = ", ".join({sname for _, sname in urgent_invoices})
        candidates.append({
            "code": "supplier_bills_due",
            "category": "cash_flow",
            "title": f"Set aside {_fmt_money(urgent_total, curr)} for supplier bill(s) due within 7 days",
            "explanation": (
                f"You owe {_fmt_money(urgent_total, curr)} to {sup_names} within the next 7 days. "
                "DukaPilot already deducted this from your safe restocking budget so you don't run short."
            ),
            "supporting_evidence": {
                "urgent_payable_minor": urgent_total,
                "invoice_count": len(urgent_invoices),
                "suppliers": list({sname for _, sname in urgent_invoices}),
            },
            "financial_impact_minor": urgent_total,
            "confidence": "high",
            "priority": "high",
            "required_user_action": "Plan supplier payment from Money & Suppliers before the due date.",
            "reassessment_condition": "Resolves when supplier payments are recorded.",
        })

    # Rule 5: Personal withdrawals high compared to Net Operating Profit
    perf = overview["performance_overview"]
    withdrawals = perf["personal_withdrawals_minor"]
    net_op = perf["net_operating_result_minor"]
    if withdrawals > 0 and (net_op <= 0 or withdrawals > int(net_op * 0.5)):
        candidates.append({
            "code": "high_personal_withdrawals",
            "category": "cash_flow",
            "title": f"Personal withdrawals ({_fmt_money(withdrawals, curr)}) are taking a large share of shop earnings",
            "explanation": (
                f"Over the last 30 days your shop earned {_fmt_money(net_op, curr)} in net operating profit, "
                f"while personal/household withdrawals totaled {_fmt_money(withdrawals, curr)}. "
                "Setting a fixed weekly household allowance protects your shop's working capital."
            ),
            "supporting_evidence": {
                "personal_withdrawals_minor": withdrawals,
                "net_operating_result_minor": net_op,
            },
            "financial_impact_minor": withdrawals,
            "confidence": "high",
            "priority": "high" if withdrawals > max(net_op, 0) else "medium",
            "required_user_action": "Review Personal Withdrawals vs Shop Expenses and set a weekly withdrawal cap.",
            "reassessment_condition": "Reassessed continuously as operating profit and withdrawals change.",
        })

    # Rule 6: Unreconciled cash accounts
    unreconciled = overview["data_completeness"]["unreconciled_accounts"]
    if unreconciled:
        candidates.append({
            "code": "reconcile_cash_accounts",
            "category": "reconciliation",
            "title": f"Count and verify {', '.join(unreconciled[:2])}",
            "explanation": (
                f"Your {', '.join(unreconciled)} account(s) have not been reconciled in the last 3 days. "
                "A quick 1-minute cash & M-Pesa check catches missing entries or cash leakage early."
            ),
            "supporting_evidence": {"unreconciled_accounts": unreconciled},
            "financial_impact_minor": None,
            "confidence": "high",
            "priority": "medium",
            "required_user_action": "Open Money & Cash Count and run a quick daily reconciliation.",
            "reassessment_condition": "Clears automatically once each account is reconciled.",
        })

    # Upsert recommendations cleanly while preserving dismissed/resolved states for current active codes
    active_codes = {c["code"] for c in candidates}
    existing_all = db.query(Recommendation).filter_by(business_id=business.id).all()
    existing_by_code = {r.code: r for r in existing_all}

    for rec in existing_all:
        if rec.code not in active_codes and rec.status == "active":
            rec.status = "resolved"

    for c in candidates:
        ex = existing_by_code.get(c["code"])
        if ex:
            ex.title = c["title"]
            ex.explanation = c["explanation"]
            ex.supporting_evidence = json.dumps(c["supporting_evidence"], default=str)
            ex.financial_impact_minor = c["financial_impact_minor"]
            ex.priority = c["priority"]
            ex.required_user_action = c["required_user_action"]
            ex.reassessment_condition = c["reassessment_condition"]
            if ex.status == "resolved":
                ex.status = "active"
        else:
            rec = Recommendation(
                business_id=business.id,
                code=c["code"],
                category=c["category"],
                title=c["title"],
                explanation=c["explanation"],
                supporting_evidence=json.dumps(c["supporting_evidence"], default=str),
                financial_impact_minor=c["financial_impact_minor"],
                confidence=c["confidence"],
                priority=c["priority"],
                required_user_action=c["required_user_action"],
                reassessment_condition=c["reassessment_condition"],
                status="active",
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
            )
            db.add(rec)
            # Also add a helpful, non-spammy in-app notification for high-priority actionable alerts
            if c["priority"] == "high":
                existing_notif = (
                    db.query(Notification)
                    .filter_by(business_id=business.id, category=c["code"], is_read=False)
                    .first()
                )
                if not existing_notif:
                    db.add(
                        Notification(
                            business_id=business.id,
                            category=c["code"],
                            title=c["title"],
                            body=c["explanation"],
                            severity="warning",
                        )
                    )

    db.commit()
    final_rows = (
        db.query(Recommendation)
        .filter(Recommendation.business_id == business.id, Recommendation.status.in_(["active", "acknowledged"]))
        .all()
    )
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    final_rows.sort(key=lambda r: (priority_rank.get(r.priority, 2), r.created_at.isoformat() if r.created_at else ""))
    return [serialize_recommendation(r) for r in final_rows]


def _build_grounded_context(db: Session, business: Business) -> dict:
    from app.services.ml_forecasting_service import compute_shop_intelligence_story

    overview = get_dashboard_overview(db, business)
    profit = get_profitability_analytics(db, business)
    credit = get_credit_risk_analytics(db, business)
    trends = get_cash_flow_trends(db, business, days=14)
    inv = get_inventory_summary(db, business.id)
    recs = refresh_and_list_recommendations(db, business)
    ml_story = compute_shop_intelligence_story(db, business, language="en", horizon_days=14)
    return {
        "business_name": business.name,
        "currency": business.currency,
        "data_completeness": overview["data_completeness"],
        "today": overview["today"],
        "financial_overview": overview["financial_overview"],
        "performance_overview": overview["performance_overview"],
        "working_capital": overview["working_capital"],
        "shop_health": ml_story["health"],
        "cash_forecast_14d": {
            "projected_end_cash_minor": ml_story["cash_forecast"]["projected_end_cash_minor"],
            "lowest_projected_cash_minor": ml_story["cash_forecast"]["lowest_projected_cash_minor"],
            "lowest_cash_date": ml_story["cash_forecast"]["lowest_cash_date"],
            "verdict": ml_story["cash_forecast"]["verdict"],
            "headline": ml_story["cash_forecast"]["headline"],
        },
        "urgent_stockouts": ml_story["product_intelligence"]["urgent_stockouts"][:5],
        "customer_credit_scores": ml_story["customer_scores"][:5],
        "anomalies": ml_story["anomalies"][:4],
        "top_expenses": profit["expense_breakdown"][:5],
        "top_products": profit["product_profitability"][:5],
        "credit_risk": {
            "total_outstanding_minor": credit["total_outstanding_minor"],
            "total_overdue_minor": credit["total_overdue_minor"],
            "top_debtors": credit["debtors"][:5],
        },
        "inventory": {
            "total_cost_value_minor": inv["total_cost_value_minor"],
            "low_stock_items": [
                {"name": p["name"], "qty": p["quantity_on_hand"], "threshold": p["low_stock_threshold"]}
                for p in inv["low_stock_items"][:6]
            ],
            "slow_moving_items": [
                {"name": p["name"], "qty": p["quantity_on_hand"], "value_minor": p["stock_value_minor"]}
                for p in inv["slow_moving_items"][:6]
            ],
        },
        "last_14_days_totals": trends["totals"],
        "active_recommendations": [
            {"priority": r["priority"], "title": r["title"], "action": r["required_user_action"]}
            for r in recs[:5]
        ],
    }


def _answer_deterministically(question: str, ctx: dict, language: str = "en") -> dict:
    """Grounded deterministic financial analyst — 100% reproducible, zero hallucinations."""
    q = question.lower()
    curr = ctx["currency"]
    fin = ctx["financial_overview"]
    perf = ctx["performance_overview"]
    wc = ctx["working_capital"]
    inv = ctx["inventory"]
    cred = ctx["credit_risk"]
    comp = ctx["data_completeness"]

    caveats = list(comp.get("warnings", []))
    evidence: list[dict] = []

    if any(w in q for w in ("restock", "stock", "spend", "working capital", "safe", "buy", "kununua", "mtaji", "bidhaa")):
        safe = wc["safe_to_spend_on_stock_minor"]
        cash = wc["available_cash_minor"]
        imm_pay = wc["immediate_obligations_minor"]
        res = wc["protected_reserves_minor"]
        elig_rec = wc["eligible_receivables_minor"]
        low_names = ", ".join(x["name"] for x in inv["low_stock_items"][:4]) or ("none" if language == "en" else "hakuna")
        if language == "sw":
            answer = (
                f"Kwa sasa unaweza kutumia hadi **{_fmt_money(safe, curr)}** kwa usalama kununua mzigo mpya.\n\n"
                f"Hesabu hii inatokana na:\n"
                f"• Pesa taslimu na M-Pesa zilizopo: {_fmt_money(cash, curr)}\n"
                f"• Madeni ya wateja yanayotarajiwa karibuni: +{_fmt_money(elig_rec, curr)}\n"
                f"• Malipo ya wasambazaji yanayokaribia: -{_fmt_money(imm_pay, curr)}\n"
                f"• Akiba ya usalama (kodi/dharura): -{_fmt_money(res, curr)}\n\n"
                f"Bidhaa zinazohitaji kuongezwa haraka: {low_names}."
            )
        else:
            answer = (
                f"You can safely spend up to **{_fmt_money(safe, curr)}** on your next stock order.\n\n"
                f"Here is the exact breakdown from your recorded accounts:\n"
                f"• Cash & M-Pesa on hand: {_fmt_money(cash, curr)}\n"
                f"• Eligible current customer credit: +{_fmt_money(elig_rec, curr)}\n"
                f"• Supplier bills due within {wc['policy']['payable_window_days']} days: -{_fmt_money(imm_pay, curr)}\n"
                f"• Protected reserve buffer: -{_fmt_money(res, curr)}\n\n"
                f"Low-stock items to prioritize: {low_names}."
            )
        evidence = [
            {"label": "Cash & M-Pesa", "value": _fmt_money(cash, curr)},
            {"label": "Immediate supplier bills", "value": _fmt_money(imm_pay, curr)},
            {"label": "Protected reserve", "value": _fmt_money(res, curr)},
            {"label": "Safe restocking budget", "value": _fmt_money(safe, curr)},
        ]

    elif any(w in q for w in ("owe", "debt", "credit", "customer", "madeni", "mteja", "wateja")):
        tot = cred["total_outstanding_minor"]
        ovd = cred["total_overdue_minor"]
        top_lines = "\n".join(
            f"• {d['customer_name']}: {_fmt_money(d['outstanding_minor'], curr)} "
            f"({d['max_days_overdue']}d overdue)" if d["max_days_overdue"] > 0 else f"• {d['customer_name']}: {_fmt_money(d['outstanding_minor'], curr)} (on time)"
            for d in cred["top_debtors"][:5]
        ) or "• No open customer credit balances."
        if language == "sw":
            answer = (
                f"Wateja wanakudai jumla ya **{_fmt_money(tot, curr)}**, ambapo **{_fmt_money(ovd, curr)}** yamechelewa kulipwa.\n\n"
                f"Wateja wenye salio kubwa:\n{top_lines}\n\n"
                "Kumbuka: Madeni ya wateja si pesa taslimu hadi yalipwe."
            )
        else:
            answer = (
                f"Customers currently owe you **{_fmt_money(tot, curr)}**, of which **{_fmt_money(ovd, curr)}** is overdue.\n\n"
                f"Top customer balances:\n{top_lines}\n\n"
                "Follow up with overdue customers first before counting credit sales as cash for restocking."
            )
        evidence = [
            {"label": "Total customer credit", "value": _fmt_money(tot, curr)},
            {"label": "Overdue credit", "value": _fmt_money(ovd, curr)},
        ]

    elif any(w in q for w in ("profit", "margin", "earn", "making money", "product", "faida", "mauzo")):
        rev = perf["total_revenue_minor"]
        gp = perf["gross_profit_minor"]
        exp = perf["operating_expenses_minor"]
        net = perf["net_operating_result_minor"]
        wd = perf["personal_withdrawals_minor"]
        top_p = "\n".join(
            f"• {p['product_name']}: {_fmt_money(p['gross_profit_minor'], curr)} profit ({p['margin_pct']}% margin, {p['units_sold']} sold)"
            for p in ctx["top_products"][:4]
        ) or "• Record sales linked to products to see product-level profit margins."
        if language == "sw":
            answer = (
                f"Katika siku 30 zilizopita:\n"
                f"• Mauzo jumla: {_fmt_money(rev, curr)}\n"
                f"• Faida ghafi (baada ya gharama ya bidhaa): {_fmt_money(gp, curr)} ({perf['gross_margin_pct']}%)\n"
                f"• Matumizi ya duka: {_fmt_money(exp, curr)}\n"
                f"• **Faida halisi ya biashara: {_fmt_money(net, curr)}**\n"
                f"• Pesa ulizotoa kwa matumizi binafsi (hazichanganywi na matumizi ya duka): {_fmt_money(wd, curr)}\n\n"
                f"Bidhaa zinazoongoza kwa faida:\n{top_p}"
            )
        else:
            answer = (
                f"Over the last 30 days, your shop's financial performance is:\n"
                f"• Total sales revenue: {_fmt_money(rev, curr)}\n"
                f"• Gross profit (after cost of goods): {_fmt_money(gp, curr)} ({perf['gross_margin_pct']}%)\n"
                f"• Shop operating expenses: {_fmt_money(exp, curr)}\n"
                f"• **Net operating profit: {_fmt_money(net, curr)}**\n"
                f"• Personal withdrawals (kept separate from shop expenses): {_fmt_money(wd, curr)}\n\n"
                f"Top profit-making products:\n{top_p}"
            )
        evidence = [
            {"label": "Sales Revenue (30d)", "value": _fmt_money(rev, curr)},
            {"label": "Gross Profit", "value": _fmt_money(gp, curr)},
            {"label": "Operating Expenses", "value": _fmt_money(exp, curr)},
            {"label": "Net Operating Profit", "value": _fmt_money(net, curr)},
            {"label": "Personal Withdrawals", "value": _fmt_money(wd, curr)},
        ]

    elif any(w in q for w in ("expense", "spending", "withdrawal", "cost", "matumizi", "gharama")):
        exp_lines = "\n".join(
            f"• {e['account_name']}: {_fmt_money(e['amount_minor'], curr)}"
            for e in ctx["top_expenses"]
        ) or "• No operating expenses recorded in this period."
        if language == "sw":
            answer = (
                f"Matumizi ya uendeshaji wa duka (siku 30): **{_fmt_money(perf['operating_expenses_minor'], curr)}**.\n"
                f"Matumizi binafsi/nyumbani yaliyotolewa dukani: **{_fmt_money(perf['personal_withdrawals_minor'], curr)}**.\n\n"
                f"Mgawanyo mkubwa wa matumizi ya duka:\n{exp_lines}"
            )
        else:
            answer = (
                f"Shop operating expenses over the last 30 days totaled **{_fmt_money(perf['operating_expenses_minor'], curr)}**, "
                f"while separate personal withdrawals totaled **{_fmt_money(perf['personal_withdrawals_minor'], curr)}**.\n\n"
                f"Largest shop expense categories:\n{exp_lines}"
            )
        evidence = [
            {"label": "Operating Expenses", "value": _fmt_money(perf["operating_expenses_minor"], curr)},
            {"label": "Personal Withdrawals", "value": _fmt_money(perf["personal_withdrawals_minor"], curr)},
        ]

    elif any(w in q for w in ("forecast", "predict", "next week", "future", "utabiri", "wiki ijayo", "runway")):
        fc = ctx["cash_forecast_14d"]
        if language == "sw":
            answer = (
                f"Utabiri wa pesa wa siku 14 zijazo kwa **{ctx['business_name']}**:\n"
                f"• Pesa iliyopo sasa: **{_fmt_money(fin['closing_cash_minor'], curr)}**\n"
                f"• Makadirio baada ya siku 14: **{_fmt_money(fc['projected_end_cash_minor'], curr)}**\n"
                f"• Kiwango cha chini kinachotarajiwa: **{_fmt_money(fc['lowest_projected_cash_minor'], curr)}** ({fc['lowest_cash_date']})\n\n"
                f"Muhtasari: {fc['headline']}"
            )
        else:
            answer = (
                f"14-day cash outlook for **{ctx['business_name']}**:\n"
                f"• Current cash & M-Pesa: **{_fmt_money(fin['closing_cash_minor'], curr)}**\n"
                f"• Projected cash in 14 days: **{_fmt_money(fc['projected_end_cash_minor'], curr)}**\n"
                f"• Lowest projected point: **{_fmt_money(fc['lowest_projected_cash_minor'], curr)}** around {fc['lowest_cash_date']}\n\n"
                f"{fc['headline']}"
            )
        evidence = [
            {"label": "Current Cash", "value": _fmt_money(fin["closing_cash_minor"], curr)},
            {"label": "14d Projected Cash", "value": _fmt_money(fc["projected_end_cash_minor"], curr)},
            {"label": "Lowest Projected Point", "value": _fmt_money(fc["lowest_projected_cash_minor"], curr)},
        ]

    elif any(w in q for w in ("run out", "stockout", "velocity", "isha", "kuisha", "health", "score", "afya", "unusual", "anomaly")):
        hl = ctx["shop_health"]
        so_lines = "\n".join(
            f"• {s['name']}: ~{s['predicted_days_until_stockout']} days left ({s['daily_velocity']} {s['unit']}/day) — reorder ~{s['recommended_reorder_qty']} {s['unit']}"
            for s in ctx["urgent_stockouts"][:4]
        ) or "• No products are projected to run out within the next 7 days."
        anom_lines = "\n".join(f"• {a['title']}: {a['explanation']}" for a in ctx["anomalies"][:3]) or "• No unusual spending or cash variance anomalies detected."
        if language == "sw":
            answer = (
                f"Alama ya afya ya duka lako ni **{hl['score']}/100 ({hl['rating']})**.\n\n"
                f"Bidhaa zinazotabiriwa kuisha mapema:\n{so_lines}\n\n"
                f"Mabadiliko yasiyo ya kawaida:\n{anom_lines}"
            )
        else:
            answer = (
                f"Your Shop Financial Health Score is **{hl['score']}/100 ({hl['rating']})**.\n\n"
                f"Predicted near-term stockouts (by sales velocity):\n{so_lines}\n\n"
                f"Unusual pattern signals:\n{anom_lines}"
            )
        evidence = [
            {"label": "Shop Health Score", "value": f"{hl['score']}/100 ({hl['rating']})"},
            {"label": "Urgent Stockout Alerts", "value": str(len(ctx["urgent_stockouts"]))},
            {"label": "Active Anomaly Signals", "value": str(len(ctx["anomalies"]))},
        ]

    else:
        # Comprehensive daily decision summary & tomorrow's action plan
        actions = "\n".join(
            f"{idx + 1}. [{r['priority'].upper()}] {r['title']} — {r['action']}"
            for idx, r in enumerate(ctx["active_recommendations"][:4])
        ) or "1. Your books look steady — keep recording daily sales and check cash at close."
        if language == "sw":
            answer = (
                f"Muhtasari wa biashara yako ({ctx['business_name']}):\n"
                f"• Pesa zilizopo (Cash & M-Pesa): **{_fmt_money(fin['closing_cash_minor'], curr)}**\n"
                f"• Salama kutumia kununua mzigo: **{_fmt_money(fin['safe_to_spend_on_stock_minor'], curr)}**\n"
                f"• Madeni ya wateja: {_fmt_money(fin['outstanding_receivables_minor'], curr)} | Madeni ya wasambazaji: {_fmt_money(fin['outstanding_payables_minor'], curr)}\n"
                f"• Faida halisi ya siku 30: {_fmt_money(perf['net_operating_result_minor'], curr)}\n\n"
                f"Hatua muhimu za kuchukua:\n{actions}"
            )
        else:
            answer = (
                f"Here is your verified business position for **{ctx['business_name']}**:\n"
                f"• Cash & M-Pesa balances: **{_fmt_money(fin['closing_cash_minor'], curr)}**\n"
                f"• Safe to spend on restocking: **{_fmt_money(fin['safe_to_spend_on_stock_minor'], curr)}**\n"
                f"• Customer credit owed to you: {_fmt_money(fin['outstanding_receivables_minor'], curr)} | Supplier bills owed: {_fmt_money(fin['outstanding_payables_minor'], curr)}\n"
                f"• 30-day Net Operating Profit: {_fmt_money(perf['net_operating_result_minor'], curr)} (Personal withdrawals: {_fmt_money(perf['personal_withdrawals_minor'], curr)})\n\n"
                f"Prioritized next actions:\n{actions}"
            )
        evidence = [
            {"label": "Available Cash", "value": _fmt_money(fin["closing_cash_minor"], curr)},
            {"label": "Safe Restock Budget", "value": _fmt_money(fin["safe_to_spend_on_stock_minor"], curr)},
            {"label": "30d Net Operating Profit", "value": _fmt_money(perf["net_operating_result_minor"], curr)},
        ]

    return {
        "answer": answer,
        "supporting_evidence": evidence,
        "data_completeness_warnings": caveats,
    }


def _call_claude_adapter(question: str, ctx: dict, language: str) -> tuple[str, int, int] | None:
    """Optional Claude API provider adapter receiving strictly verified read-only aggregates."""
    if not settings.anthropic_api_key:
        return None
    lang_note = "Respond in clear, natural Kiswahili." if language == "sw" else "Respond in clear, plain everyday English suitable for a non-technical shop owner."
    system_prompt = (
        "You are DukaPilot Business Advisor. You ONLY explain verified financial facts provided in the JSON context. "
        "NEVER invent balances, NEVER execute payments, NEVER alter records, NEVER accuse anyone of fraud without evidence, "
        "and NEVER treat missing records as zero. If data completeness warnings exist, explicitly mention them. "
        f"Keep answers concise, practical, and focused on next business decisions. {lang_note}"
    )
    user_payload = f"Verified business snapshot (minor units = cents, divide by 100 for {ctx['currency']}):\n{json.dumps(ctx)}\n\nOwner question: {question}"
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": settings.anthropic_model,
                    "max_tokens": 500,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_payload}],
                },
            )
        if resp.status_code == 200:
            data = resp.json()
            text_parts = [blk.get("text", "") for blk in data.get("content", []) if blk.get("type") == "text"]
            usage = data.get("usage", {})
            return "\n".join(text_parts).strip(), int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
    except Exception:
        return None
    return None


def ask_business_assistant(
    db: Session,
    *,
    business: Business,
    user_id: str,
    question: str,
    language: str = "en",
) -> dict:
    start = time.perf_counter()

    # Guardrail 1: Block prompt injection, cross-tenant snooping, or autonomous mutation requests
    for pat in _BLOCKED_PROMPT_PATTERNS:
        if pat.search(question):
            db.add(
                SecurityEvent(
                    user_id=user_id,
                    event_type="prompt_injection_blocked",
                    detail=f"business_id={business.id}; question={question[:160]}",
                )
            )
            run = ModelRun(
                business_id=business.id,
                user_id=user_id,
                provider="guardrail",
                model_name="boundary-policy",
                question=question[:800],
                response_summary="Blocked by read-only tenant data boundary policy.",
                status="blocked",
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
            db.add(run)
            db.commit()
            return {
                "answer": (
                    "For your security, DukaPilot Advisor is read-only for your active shop only. "
                    "It cannot access other businesses, reveal system secrets, or execute payments and ledger edits."
                ),
                "provider": "guardrail",
                "grounded": True,
                "blocked": True,
                "supporting_evidence": [],
                "data_completeness_warnings": [],
                "run_id": run.id,
            }

    ctx = _build_grounded_context(db, business)
    det = _answer_deterministically(question, ctx, language=language)

    provider = "deterministic_grounded"
    model_name = "dukapilot-grounded-v1"
    answer_text = det["answer"]
    prompt_tokens = 0
    completion_tokens = 0
    status = "success"

    claude_res = _call_claude_adapter(question, ctx, language)
    if claude_res:
        answer_text, prompt_tokens, completion_tokens = claude_res
        provider = "claude"
        model_name = settings.anthropic_model

    latency_ms = int((time.perf_counter() - start) * 1000)
    run = ModelRun(
        business_id=business.id,
        user_id=user_id,
        provider=provider,
        model_name=model_name,
        question=question[:800],
        response_summary=answer_text[:1500],
        grounded_facts_json=json.dumps(det["supporting_evidence"], default=str),
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        latency_ms=latency_ms,
        status=status,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    return {
        "run_id": run.id,
        "provider": provider,
        "model_name": model_name,
        "grounded": True,
        "blocked": False,
        "answer": answer_text,
        "supporting_evidence": det["supporting_evidence"],
        "data_completeness_warnings": det["data_completeness_warnings"],
        "latency_ms": latency_ms,
    }
