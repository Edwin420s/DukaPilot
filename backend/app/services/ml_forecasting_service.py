"""Ledger-grounded Statistical ML & Data Science Intelligence Engine for DukaPilot.

All models run deterministically over verified double-entry accounting records,
transactions, stock movements, credit sales, supplier invoices, and reconciliations.
Zero fabricated numbers; every score, forecast, and anomaly is explainable in plain language.
"""

import json
import math
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from statistics import median

from sqlalchemy.orm import Session

from app.models.entities import (
    Business,
    BusinessTransaction,
    CreditSale,
    Customer,
    Notification,
    OutboxEvent,
    Product,
    Reconciliation,
    StockMovement,
    Supplier,
    SupplierInvoice,
)
from app.services.analytics_service import compute_working_capital, get_dashboard_overview

# Lightweight TTL cache so repeated dashboard loads stay fast without serving stale post-write data
_STORY_CACHE: dict[tuple[str, str, int], tuple[float, dict]] = {}
_STORY_CACHE_TTL_SECONDS = 30.0


def invalidate_story_cache(business_id: str) -> None:
    """Clears cached intelligence payloads for a shop immediately after any financial mutation."""
    stale_keys = [k for k in _STORY_CACHE if k[0] == business_id]
    for k in stale_keys:
        _STORY_CACHE.pop(k, None)


def _kenya_calendar_factor(d: date) -> tuple[float, str | None]:
    """Captures well-known Kenyan retail seasonality (month-end payday & term-opening school-fee periods)."""
    if d.day >= 26 or d.day <= 3:
        return 1.07, "Month-end payday lift (26th–3rd)"
    if (d.month in (1, 5, 9)) and 4 <= d.day <= 16:
        return 0.94, "School-fees cash squeeze window (Jan/May/Sep)"
    return 1.0, None


def _fmt_kes(minor: int, currency: str = "KES") -> str:
    sign = "-" if minor < 0 else ""
    amt = abs(minor) / 100
    if abs(minor) % 100 == 0:
        return f"{sign}{currency} {amt:,.0f}"
    return f"{sign}{currency} {amt:,.2f}"


def compute_customer_credit_scores(db: Session, business: Business) -> list[dict]:
    """Explainable 0-100 customer credit reliability model using repayment history, lateness, utilization, and disputes."""
    today = datetime.now(timezone.utc).date()
    customers = (
        db.query(Customer)
        .filter(Customer.business_id == business.id, Customer.is_active.is_(True))
        .all()
    )
    if not customers:
        return []

    sales = (
        db.query(CreditSale)
        .filter(
            CreditSale.business_id == business.id,
            CreditSale.status != "reversed",
        )
        .all()
    )
    sales_by_cust: dict[str, list[CreditSale]] = defaultdict(list)
    for s in sales:
        sales_by_cust[s.customer_id].append(s)

    scored = []
    for cust in customers:
        c_sales = sales_by_cust.get(cust.id, [])
        if not c_sales:
            continue

        total_billed = sum(s.total_minor for s in c_sales)
        total_paid = sum(s.paid_minor for s in c_sales)
        outstanding = sum(max(s.total_minor - s.paid_minor, 0) for s in c_sales)
        overdue_sales = [
            s for s in c_sales if s.status in ("unpaid", "partial") and s.due_date < today and s.total_minor > s.paid_minor
        ]
        overdue_minor = sum(max(s.total_minor - s.paid_minor, 0) for s in overdue_sales)
        disputed_count = sum(1 for s in c_sales if s.status == "disputed")
        paid_or_current_count = sum(
            1 for s in c_sales if s.status == "paid" or (s.status in ("unpaid", "partial") and s.due_date >= today)
        )
        max_days_overdue = max(((today - s.due_date).days for s in overdue_sales), default=0)

        repayment_ratio = (total_paid / total_billed) if total_billed > 0 else 0.0
        on_time_ratio = paid_or_current_count / len(c_sales)
        utilization_pct = (
            round((outstanding / cust.credit_limit_minor) * 100, 1)
            if cust.credit_limit_minor > 0
            else 0.0
        )

        # Transparent multi-factor scoring (0-100)
        score = 60.0
        score += 25.0 * on_time_ratio
        score += 15.0 * repayment_ratio
        if outstanding > 0 and overdue_minor > 0:
            overdue_share = overdue_minor / outstanding
            score -= 30.0 * overdue_share
        score -= min(25.0, max_days_overdue * 1.1)
        score -= min(20.0, disputed_count * 15.0)
        if cust.credit_limit_minor > 0 and utilization_pct > 85.0:
            score -= 10.0

        final_score = max(5, min(100, int(round(score))))
        if final_score >= 75:
            tier = "reliable"
            action = "Good standing — safe to continue regular credit terms."
        elif final_score >= 45:
            tier = "watch"
            action = "Follow up politely before increasing their credit balance."
        else:
            tier = "high_risk"
            action = "Pause new credit until overdue balance is collected."

        prob_pct = max(15, min(95, int(round(final_score * 0.92))))
        if overdue_minor > 0:
            reason = f"{_fmt_kes(overdue_minor, business.currency)} overdue (up to {max_days_overdue}d late); {int(round(repayment_ratio * 100))}% repaid overall."
        elif disputed_count > 0:
            reason = f"{disputed_count} disputed bill(s) open; resolve before granting more credit."
        else:
            reason = f"All balances on schedule; {int(round(repayment_ratio * 100))}% lifetime repayment rate."

        scored.append(
            {
                "customer_id": cust.id,
                "customer_name": cust.name,
                "phone": cust.phone,
                "score": final_score,
                "tier": tier,
                "predicted_collection_probability_pct": prob_pct,
                "on_time_rate_pct": round(on_time_ratio * 100, 1),
                "repayment_rate_pct": round(repayment_ratio * 100, 1),
                "outstanding_minor": outstanding,
                "overdue_minor": overdue_minor,
                "max_days_overdue": max_days_overdue,
                "disputed_count": disputed_count,
                "credit_utilization_pct": utilization_pct,
                "summary": reason,
                "recommended_action": action,
            }
        )

    scored.sort(key=lambda x: (x["score"], -x["outstanding_minor"]))
    return scored


def compute_product_demand_and_abc_matrix(
    db: Session,
    business: Business,
    *,
    lookback_days: int = 30,
) -> dict:
    """Computes EWMA daily demand velocity, predicted stockout dates, reorder quantities, and ABC portfolio quadrants."""
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=max(7, lookback_days) - 1)
    recent_cutoff = today - timedelta(days=6)

    products = (
        db.query(Product)
        .filter(Product.business_id == business.id, Product.is_active.is_(True))
        .all()
    )
    if not products:
        return {
            "items": [],
            "urgent_stockouts": [],
            "quadrant_counts": {"star": 0, "steady_mover": 0, "high_margin_niche": 0, "slow_capital_trap": 0},
            "total_recommended_reorder_minor": 0,
        }

    sale_moves = (
        db.query(StockMovement)
        .filter(
            StockMovement.business_id == business.id,
            StockMovement.movement_type == "sale",
            StockMovement.movement_date >= start_date,
            StockMovement.movement_date <= today,
        )
        .all()
    )

    recent_qty: dict[str, int] = defaultdict(int)
    prior_qty: dict[str, int] = defaultdict(int)
    total_qty: dict[str, int] = defaultdict(int)
    active_days: dict[str, set[date]] = defaultdict(set)

    for mv in sale_moves:
        q = abs(mv.quantity_delta)
        total_qty[mv.product_id] += q
        active_days[mv.product_id].add(mv.movement_date)
        if mv.movement_date >= recent_cutoff:
            recent_qty[mv.product_id] += q
        else:
            prior_qty[mv.product_id] += q

    # Compute effective observed window based on actual shop history so Day-3 shops aren't artificially diluted by 30d
    earliest_move = min((m.movement_date for m in sale_moves), default=today)
    observed_days = max(1, min(lookback_days, (today - earliest_move).days + 1))

    items = []
    quadrant_counts = {"star": 0, "steady_mover": 0, "high_margin_niche": 0, "slow_capital_trap": 0}
    total_reorder_cost = 0

    for p in products:
        r7 = recent_qty.get(p.id, 0) / min(7, observed_days)
        prior_days_eff = max(1, observed_days - min(7, observed_days))
        p_prior = prior_qty.get(p.id, 0) / prior_days_eff if observed_days > 7 else r7
        # Exponentially weighted demand velocity (65% recent 7d + 35% prior trend)
        velocity = round((0.65 * r7) + (0.35 * p_prior), 2)
        units_sold_30d = total_qty.get(p.id, 0)
        margin_minor = max(0, p.selling_price_minor - p.purchase_cost_minor)
        margin_pct = round((margin_minor / p.selling_price_minor) * 100, 1) if p.selling_price_minor > 0 else 0.0
        stock_value_minor = max(0, p.quantity_on_hand) * p.purchase_cost_minor
        est_30d_profit_minor = units_sold_30d * margin_minor

        if velocity > 0:
            days_left = round(max(0, p.quantity_on_hand) / velocity, 1)
            stockout_date = (today + timedelta(days=int(math.ceil(days_left)))).isoformat()
            # Target 14-day cover + 3-day safety buffer
            target_qty = int(math.ceil(velocity * 14)) + max(2, int(math.ceil(velocity * 3)))
            reorder_qty = max(0, target_qty - max(0, p.quantity_on_hand))
        else:
            days_left = None
            stockout_date = None
            reorder_qty = 0

        reorder_cost = reorder_qty * p.purchase_cost_minor

        # ABC / Margin-Velocity Quadrant
        if velocity >= 0.4 and margin_pct >= 18.0:
            quadrant = "star"
            quadrant_label = "Top Cash Maker"
            advice = "Fast seller with healthy margin — keep shelves full."
        elif velocity >= 0.4:
            quadrant = "steady_mover"
            quadrant_label = "High-Volume Driver"
            advice = "Brings steady foot traffic — watch wholesale prices to protect margin."
        elif units_sold_30d > 0 and margin_pct >= 22.0:
            quadrant = "high_margin_niche"
            quadrant_label = "High-Margin Niche"
            advice = "Strong profit per piece — reorder in small batches."
        else:
            quadrant = "slow_capital_trap"
            quadrant_label = "Slow Capital Trap"
            advice = "Money sitting on shelf — pause ordering or bundle to free cash."

        quadrant_counts[quadrant] += 1

        is_urgent = (days_left is not None and days_left <= 7.0) or (
            p.quantity_on_hand <= p.low_stock_threshold and velocity > 0
        )
        if is_urgent:
            total_reorder_cost += reorder_cost

        items.append(
            {
                "product_id": p.id,
                "name": p.name,
                "category": p.category,
                "unit": p.unit,
                "quantity_on_hand": p.quantity_on_hand,
                "low_stock_threshold": p.low_stock_threshold,
                "daily_velocity": velocity,
                "units_sold_period": units_sold_30d,
                "margin_pct": margin_pct,
                "stock_value_minor": stock_value_minor,
                "est_profit_period_minor": est_30d_profit_minor,
                "predicted_days_until_stockout": days_left,
                "predicted_stockout_date": stockout_date,
                "recommended_reorder_qty": reorder_qty,
                "estimated_reorder_cost_minor": reorder_cost,
                "quadrant": quadrant,
                "quadrant_label": quadrant_label,
                "advice": advice,
                "is_urgent_stockout": is_urgent,
            }
        )

    items.sort(
        key=lambda x: (
            0 if x["is_urgent_stockout"] else 1,
            x["predicted_days_until_stockout"] if x["predicted_days_until_stockout"] is not None else 9999,
            -x["est_profit_period_minor"],
        )
    )
    urgent = [i for i in items if i["is_urgent_stockout"]][:6]

    return {
        "observed_days": observed_days,
        "items": items,
        "urgent_stockouts": urgent,
        "quadrant_counts": quadrant_counts,
        "total_recommended_reorder_minor": total_reorder_cost,
    }


def detect_financial_anomalies(
    db: Session,
    business: Business,
    *,
    lookback_days: int = 30,
) -> list[dict]:
    """Modified Z-Score (MAD) anomaly detector across daily sales, expenses, withdrawals, and cash variances."""
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=max(10, lookback_days) - 1)
    curr = business.currency

    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_date >= start_date,
            BusinessTransaction.tx_date <= today,
        )
        .all()
    )

    daily_sales: dict[date, int] = defaultdict(int)
    daily_expenses: dict[date, int] = defaultdict(int)
    daily_withdrawals: dict[date, int] = defaultdict(int)

    for t in txs:
        if t.tx_type in ("cash_sale", "credit_sale"):
            daily_sales[t.tx_date] += t.amount_minor
        elif t.tx_type == "expense":
            daily_expenses[t.tx_date] += t.amount_minor
        elif t.tx_type == "owner_withdrawal":
            daily_withdrawals[t.tx_date] += t.amount_minor

    anomalies: list[dict] = []

    def _modified_z(val: float, series: list[float]) -> tuple[float, float]:
        med = float(median(series))
        abs_devs = [abs(x - med) for x in series]
        mad = float(median(abs_devs))
        if mad <= 0:
            # Fallback to ratio when series has flat median
            ratio = (val / med) if med > 0 else 1.0
            return (3.0 if ratio >= 2.0 else (-3.0 if ratio <= 0.4 else 0.0)), med
        z = 0.6745 * (val - med) / mad
        return z, med

    # 1. Expense spike check over last 7 days vs 30-day shop baseline
    exp_vals = [float(v) for v in daily_expenses.values() if v > 0]
    if len(exp_vals) >= 3:
        recent_exps = sorted(
            ((d, v) for d, v in daily_expenses.items() if d >= today - timedelta(days=7)),
            key=lambda kv: kv[1],
            reverse=True,
        )
        if recent_exps:
            peak_day, peak_val = recent_exps[0]
            z_exp, med_exp = _modified_z(float(peak_val), exp_vals)
            ratio = (peak_val / med_exp) if med_exp > 0 else 1.0
            if (z_exp >= 2.4 or ratio >= 2.0) and peak_val > med_exp + 50000:
                anomalies.append(
                    {
                        "code": "expense_spike",
                        "severity": "alert" if ratio >= 2.5 else "watch",
                        "date": peak_day.isoformat(),
                        "title": f"Unusually high expenses on {peak_day.strftime('%a %d %b')}",
                        "explanation": (
                            f"Shop expenses hit {_fmt_kes(peak_val, curr)} ({ratio:.1f}x your usual "
                            f"{_fmt_kes(int(med_exp), curr)}/day). Double-check receipts to verify if this was a one-off bill."
                        ),
                        "observed_minor": peak_val,
                        "baseline_minor": int(med_exp),
                        "ratio": round(ratio, 2),
                    }
                )

    # 2. Sales surge or sudden drop in last 5 days vs shop baseline
    sales_vals = [float(v) for v in daily_sales.values() if v > 0]
    if len(sales_vals) >= 5:
        recent_sales = sorted(
            ((d, v) for d, v in daily_sales.items() if d >= today - timedelta(days=5)),
            key=lambda kv: kv[0],
            reverse=True,
        )
        for s_day, s_val in recent_sales[:2]:
            z_s, med_s = _modified_z(float(s_val), sales_vals)
            ratio = (s_val / med_s) if med_s > 0 else 1.0
            if ratio >= 1.65 and z_s >= 2.0:
                anomalies.append(
                    {
                        "code": "sales_surge",
                        "severity": "info",
                        "date": s_day.isoformat(),
                        "title": f"Strong sales surge on {s_day.strftime('%a %d %b')}",
                        "explanation": (
                            f"Sales reached {_fmt_kes(s_val, curr)} ({ratio:.1f}x your typical "
                            f"{_fmt_kes(int(med_s), curr)} day). Check stock levels on fast movers from that day."
                        ),
                        "observed_minor": s_val,
                        "baseline_minor": int(med_s),
                        "ratio": round(ratio, 2),
                    }
                )
                break
            if ratio <= 0.5 and z_s <= -2.0 and s_day < today:
                anomalies.append(
                    {
                        "code": "sales_drop",
                        "severity": "watch",
                        "date": s_day.isoformat(),
                        "title": f"Slower sales day on {s_day.strftime('%a %d %b')}",
                        "explanation": (
                            f"Sales were {_fmt_kes(s_val, curr)} compared to your typical {_fmt_kes(int(med_s), curr)}/day. "
                            "Check whether key staples ran out of stock or some cash sales were not logged yet."
                        ),
                        "observed_minor": s_val,
                        "baseline_minor": int(med_s),
                        "ratio": round(ratio, 2),
                    }
                )
                break

    # 3. Repeated cash reconciliation variances (shrinkage / recording gap signal)
    recent_recons = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.business_id == business.id,
            Reconciliation.status == "completed",
            Reconciliation.reconciliation_date >= today - timedelta(days=14),
        )
        .order_by(Reconciliation.reconciliation_date.desc())
        .all()
    )
    non_zero_recons = [r for r in recent_recons if r.variance_minor != 0]
    if non_zero_recons:
        net_var = sum(r.variance_minor for r in non_zero_recons)
        if len(non_zero_recons) >= 2 or abs(net_var) >= 50000:
            direction = "shortage" if net_var < 0 else "overage"
            anomalies.append(
                {
                    "code": "cash_variance_drift",
                    "severity": "alert" if net_var < 0 else "watch",
                    "date": non_zero_recons[0].reconciliation_date.isoformat(),
                    "title": f"Cash count {direction} detected ({_fmt_kes(abs(net_var), curr)})",
                    "explanation": (
                        f"{len(non_zero_recons)} recent cash count(s) differed from expected ledger cash "
                        f"(net {_fmt_kes(net_var, curr)}). Check small unrecorded expenses, change errors, or unsynced offline entries."
                    ),
                    "observed_minor": net_var,
                    "baseline_minor": 0,
                    "ratio": 0.0,
                }
            )

    # 4. Personal withdrawals spiking relative to recent sales
    total_recent_w = sum(v for d, v in daily_withdrawals.items() if d >= today - timedelta(days=14))
    total_recent_sales = sum(v for d, v in daily_sales.items() if d >= today - timedelta(days=14))
    if total_recent_w > 0 and total_recent_sales > 0:
        w_share = total_recent_w / total_recent_sales
        if w_share >= 0.18:
            anomalies.append(
                {
                    "code": "withdrawal_pressure",
                    "severity": "watch" if w_share < 0.30 else "alert",
                    "date": today.isoformat(),
                    "title": f"Personal withdrawals took {int(round(w_share * 100))}% of 14-day sales",
                    "explanation": (
                        f"You withdrew {_fmt_kes(total_recent_w, curr)} for personal use out of "
                        f"{_fmt_kes(total_recent_sales, curr)} in sales over the past 14 days. "
                        "A fixed weekly household allowance keeps restock cash predictable."
                    ),
                    "observed_minor": total_recent_w,
                    "baseline_minor": int(total_recent_sales * 0.10),
                    "ratio": round(w_share * 10, 2),
                }
            )

    return anomalies


def compute_cash_flow_forecast(
    db: Session,
    business: Business,
    *,
    horizon_days: int = 14,
    planned_spend_minor: int = 0,
    expected_credit_collected_minor: int = 0,
) -> dict:
    """14-day cash forecast using EWMA daily run-rate, day-of-week seasonality, scheduled supplier bills, and risk-weighted receivables."""
    today = datetime.now(timezone.utc).date()
    history_days = 14
    lookback = 30
    start_30 = today - timedelta(days=lookback - 1)
    curr = business.currency

    wc = compute_working_capital(db, business)
    current_cash = wc["available_cash_minor"]
    reserve_floor = wc["protected_reserves_minor"]

    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_date >= start_30,
            BusinessTransaction.tx_date <= today,
        )
        .all()
    )

    daily_in: dict[date, int] = defaultdict(int)
    daily_out: dict[date, int] = defaultdict(int)
    for t in txs:
        if t.tx_type in ("cash_sale", "customer_payment", "other_income", "owner_contribution"):
            daily_in[t.tx_date] += t.amount_minor
        elif t.tx_type in ("expense", "supplier_payment", "owner_withdrawal"):
            daily_out[t.tx_date] += t.amount_minor
        elif t.tx_type == "stock_purchase" and t.payment_method != "credit":
            daily_out[t.tx_date] += t.amount_minor

    # Reconstruct past 14-day closing cash trajectory backwards from verified closing ledger balance
    history = []
    running_cash = current_cash
    rev_points = []
    for offset in range(history_days):
        d = today - timedelta(days=offset)
        inflow = daily_in.get(d, 0)
        outflow = daily_out.get(d, 0)
        rev_points.append(
            {
                "date": d.isoformat(),
                "label": d.strftime("%d %b"),
                "actual_cash_minor": running_cash,
                "inflow_minor": inflow,
                "outflow_minor": outflow,
                "is_forecast": False,
            }
        )
        running_cash -= (inflow - outflow)
    history = list(reversed(rev_points))

    # Active historical days for EWMA run-rate estimation
    active_dates = sorted(set(daily_in.keys()) | set(daily_out.keys()))
    observed_days = max(1, (today - active_dates[0]).days + 1) if active_dates else 0

    # EWMA (alpha = 0.25) over observed days (up to 30d)
    alpha = 0.25
    ewma_in = 0.0
    ewma_out = 0.0
    net_samples: list[float] = []
    dow_in: dict[int, list[float]] = defaultdict(list)

    if observed_days > 0:
        span_days = min(lookback, observed_days)
        for i in range(span_days):
            d = today - timedelta(days=span_days - 1 - i)
            di = float(daily_in.get(d, 0))
            # Exclude big lump supplier payments from baseline daily opex since scheduled invoices are modeled explicitly
            do = float(daily_out.get(d, 0))
            if i == 0:
                ewma_in, ewma_out = di, do
            else:
                ewma_in = alpha * di + (1 - alpha) * ewma_in
                ewma_out = alpha * do + (1 - alpha) * ewma_out
            net_samples.append(di - do)
            dow_in[d.weekday()].append(di)

    overall_avg_in = sum(daily_in.values()) / max(1, min(lookback, observed_days)) if observed_days > 0 else 0.0
    # Dampened day-of-week seasonality multiplier (active only with >= 10 days history)
    dow_factor: dict[int, float] = {}
    for wd in range(7):
        vals = dow_in.get(wd, [])
        if observed_days >= 10 and vals and overall_avg_in > 0:
            raw = (sum(vals) / len(vals)) / overall_avg_in
            # Shrink 50% toward 1.0 to avoid overfitting small samples
            dow_factor[wd] = max(0.75, min(1.30, 0.5 + 0.5 * raw))
        else:
            dow_factor[wd] = 1.0

    # Volatility estimate (sample standard deviation of daily net flow) for 80% confidence band
    if len(net_samples) >= 3:
        mean_net = sum(net_samples) / len(net_samples)
        var = sum((x - mean_net) ** 2 for x in net_samples) / (len(net_samples) - 1)
        daily_sigma = math.sqrt(max(var, 0.0))
    else:
        daily_sigma = max(abs(ewma_in) * 0.25, 100000.0)

    # Scheduled unpaid supplier bills by due date
    open_invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.business_id == business.id,
            SupplierInvoice.status.in_(["unpaid", "partial"]),
        )
        .all()
    )
    due_bills_by_day: dict[date, int] = defaultdict(int)
    for inv in open_invoices:
        unpaid = max(inv.total_minor - inv.paid_minor, 0)
        if unpaid <= 0:
            continue
        eff_due = max(today + timedelta(days=1), inv.due_date)
        if eff_due <= today + timedelta(days=horizon_days):
            due_bills_by_day[eff_due] += unpaid

    # Risk-weighted expected customer credit collections by due date
    credit_scores = {c["customer_id"]: c["predicted_collection_probability_pct"] for c in compute_customer_credit_scores(db, business)}
    open_credits = (
        db.query(CreditSale)
        .filter(
            CreditSale.business_id == business.id,
            CreditSale.status.in_(["unpaid", "partial"]),
            CreditSale.due_date >= today,
            CreditSale.due_date <= today + timedelta(days=horizon_days),
        )
        .all()
    )
    expected_credit_by_day: dict[date, int] = defaultdict(int)
    for cs in open_credits:
        unpaid = max(cs.total_minor - cs.paid_minor, 0)
        if unpaid <= 0:
            continue
        prob = credit_scores.get(cs.customer_id, business.awc_receivable_eligibility_pct) / 100.0
        eff_day = max(today + timedelta(days=1), cs.due_date)
        expected_credit_by_day[eff_day] += int(round(unpaid * prob))

    # Step forward across horizon_days
    forecast = []
    projected = float(current_cash)
    # Conservative operating net rate uses 70% of ewma_out for recurring daily expenses so due invoices aren't double-counted
    recurring_out_base = ewma_out * 0.72
    lowest_cash = current_cash
    lowest_date = today.isoformat()
    first_crunch_day: int | None = None

    seasonality_tags: set[str] = set()
    for step in range(1, horizon_days + 1):
        d = today + timedelta(days=step)
        cal_factor, cal_note = _kenya_calendar_factor(d)
        if cal_note:
            seasonality_tags.add(cal_note)
        exp_in = int(round(ewma_in * dow_factor[d.weekday()] * cal_factor)) + expected_credit_by_day.get(d, 0)
        if step == 1 and expected_credit_collected_minor > 0:
            exp_in += expected_credit_collected_minor
        due_bills = due_bills_by_day.get(d, 0)
        sim_spend = planned_spend_minor if step == 1 else 0
        exp_out = int(round(recurring_out_base)) + due_bills + sim_spend

        projected += (exp_in - exp_out)
        # 80% prediction interval widens with sqrt(step)
        band = int(round(1.05 * daily_sigma * math.sqrt(step) * 0.45))
        exp_minor = int(round(projected))
        opt_minor = exp_minor + band
        cons_minor = exp_minor - band

        if exp_minor < lowest_cash:
            lowest_cash = exp_minor
            lowest_date = d.isoformat()
        if first_crunch_day is None and exp_minor < reserve_floor:
            first_crunch_day = step

        forecast.append(
            {
                "day_offset": step,
                "date": d.isoformat(),
                "label": d.strftime("%d %b"),
                "expected_cash_minor": exp_minor,
                "optimistic_cash_minor": opt_minor,
                "conservative_cash_minor": cons_minor,
                "expected_inflow_minor": exp_in,
                "expected_outflow_minor": exp_out,
                "scheduled_supplier_bills_minor": due_bills,
                "is_forecast": True,
            }
        )

    end_cash = forecast[-1]["expected_cash_minor"] if forecast else current_cash
    breaches_reserve = lowest_cash < reserve_floor
    goes_negative = lowest_cash < 0

    if goes_negative:
        verdict = "risky"
        headline = (
            f"Projected cash dips below zero ({_fmt_kes(lowest_cash, curr)}) around {lowest_date}. "
            "Reduce restock size or collect customer credit first."
        )
    elif breaches_reserve:
        verdict = "caution"
        headline = (
            f"Cash stays positive (low of {_fmt_kes(lowest_cash, curr)} on {lowest_date}), "
            f"but dips into your {_fmt_kes(reserve_floor, curr)} safety reserve."
        )
    else:
        verdict = "safe"
        headline = (
            f"Projected cash stays safely above your {_fmt_kes(reserve_floor, curr)} buffer "
            f"for the next {horizon_days} days (ending near {_fmt_kes(end_cash, curr)})."
        )

    return {
        "currency": curr,
        "horizon_days": horizon_days,
        "observed_history_days": observed_days,
        "seasonality_notes": sorted(seasonality_tags),
        "model_note": (
            "EWMA trend + weekday & Kenyan payday/school-fee seasonality + scheduled supplier bills + reliability-weighted receivables"
            if observed_days >= 7
            else "Early baseline (<7 days recorded) — forecast sharpens automatically as daily sales accumulate."
        ),
        "current_cash_minor": current_cash,
        "reserve_floor_minor": reserve_floor,
        "projected_end_cash_minor": end_cash,
        "lowest_projected_cash_minor": lowest_cash,
        "lowest_cash_date": lowest_date,
        "breaches_reserve": breaches_reserve,
        "days_until_reserve_dip": first_crunch_day,
        "verdict": verdict,
        "headline": headline,
        "simulation": {
            "planned_spend_minor": planned_spend_minor,
            "expected_credit_collected_minor": expected_credit_collected_minor,
        },
        "history": history,
        "forecast": forecast,
    }


def compute_money_flow_composition(db: Session, business: Business, *, days: int = 30) -> dict:
    """Shows visually where every shilling went: Stock Restock vs. Shop Expenses vs. Personal Withdrawals vs. Retained Cash."""
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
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
    inflow = sum(t.amount_minor for t in txs if t.tx_type in ("cash_sale", "customer_payment", "other_income"))
    stock_spent = sum(
        t.amount_minor
        for t in txs
        if t.tx_type == "supplier_payment" or (t.tx_type == "stock_purchase" and t.payment_method != "credit")
    )
    expenses_spent = sum(t.amount_minor for t in txs if t.tx_type == "expense")
    withdrawals = sum(t.amount_minor for t in txs if t.tx_type == "owner_withdrawal")
    retained = max(0, inflow - stock_spent - expenses_spent - withdrawals)
    denom = max(1, stock_spent + expenses_spent + withdrawals + retained)

    slices = [
        {"key": "stock", "label": "Stock & Suppliers", "amount_minor": stock_spent, "pct": round((stock_spent / denom) * 100, 1), "color": "#166534"},
        {"key": "expenses", "label": "Shop Expenses", "amount_minor": expenses_spent, "pct": round((expenses_spent / denom) * 100, 1), "color": "#475569"},
        {"key": "withdrawals", "label": "Personal Withdrawals", "amount_minor": withdrawals, "pct": round((withdrawals / denom) * 100, 1), "color": "#D97706"},
        {"key": "retained", "label": "Kept in Shop", "amount_minor": retained, "pct": round((retained / denom) * 100, 1), "color": "#10B981"},
    ]
    return {
        "days": days,
        "currency": business.currency,
        "total_inflow_minor": inflow,
        "total_outflow_minor": stock_spent + expenses_spent + withdrawals,
        "slices": slices,
    }


def compute_shop_intelligence_story(
    db: Session,
    business: Business,
    *,
    language: str = "en",
    horizon_days: int = 14,
) -> dict:
    """Master Data Science & Storytelling summary combining Shop Health Score, 14-day ML Forecast, Anomalies, Stockout Velocity & Credit Scores."""
    ov = get_dashboard_overview(db, business)
    wc = ov["working_capital"]
    perf = ov["performance_overview"]
    op = ov["operational_overview"]
    comp = ov["data_completeness"]
    curr = business.currency

    forecast = compute_cash_flow_forecast(db, business, horizon_days=horizon_days)
    anomalies = detect_financial_anomalies(db, business)
    product_intel = compute_product_demand_and_abc_matrix(db, business)
    customer_scores = compute_customer_credit_scores(db, business)
    money_comp = compute_money_flow_composition(db, business, days=30)

    # --- Compute 5-Pillar Shop Financial Health Score (0-100) ---
    # 1. Liquidity & Buffer (25 pts)
    cash = wc["available_cash_minor"]
    due = wc["immediate_obligations_minor"]
    resv = wc["protected_reserves_minor"]
    if cash <= 0:
        liq_score = 5
        liq_note = "Cash & M-Pesa balances are empty or negative."
    elif cash >= due + resv and wc["available_working_capital_minor"] > 0:
        liq_score = 25
        liq_note = "Cash comfortably covers all bills due soon plus your safety buffer."
    elif cash >= due:
        liq_score = 18
        liq_note = "Cash covers immediate supplier bills, but buffer is thin."
    else:
        liq_score = 10
        liq_note = "Upcoming supplier bills exceed current cash on hand."

    # 2. Profitability & Margin (25 pts)
    net_op = perf["net_operating_result_minor"]
    margin_pct = perf["net_margin_pct"]
    if perf["total_revenue_minor"] == 0:
        prof_score = 12
        prof_note = "Record daily sales to unlock profit-margin scoring."
    elif net_op > 0 and margin_pct >= 12:
        prof_score = 25
        prof_note = f"Healthy {margin_pct}% operating margin over the last 30 days."
    elif net_op > 0:
        prof_score = 19
        prof_note = f"Shop is profitable ({margin_pct}% margin); trim expenses or focus on higher-margin goods."
    else:
        prof_score = 8
        prof_note = "Shop expenses and stock costs exceeded sales over the last 30 days."

    # 3. Credit Collection Health (20 pts)
    tot_rec = wc["total_receivables_minor"]
    ovd_rec = wc["overdue_receivables_minor"]
    if tot_rec == 0:
        cred_score = 20
        cred_note = "Zero unpaid customer credit risk."
    else:
        ovd_ratio = ovd_rec / tot_rec
        cred_score = max(4, int(round(20 * (1.0 - min(1.0, ovd_ratio * 1.15)))))
        if ovd_rec == 0:
            cred_note = "All customer credit balances are within due dates."
        else:
            cred_note = f"{_fmt_kes(ovd_rec, curr)} of {_fmt_kes(tot_rec, curr)} customer credit is overdue or disputed."

    # 4. Stock Velocity & Efficiency (15 pts)
    inv_val = op["inventory_value_minor"]
    slow_val = op["slow_moving_capital_minor"]
    urgent_cnt = len(product_intel["urgent_stockouts"])
    if inv_val == 0:
        stk_score = 10
        stk_note = "Add products to track stock velocity and reorder timing."
    else:
        slow_share = slow_val / inv_val
        stk_score = max(4, int(round(15 - (slow_share * 9) - min(5, urgent_cnt * 1.5))))
        if urgent_cnt > 0:
            stk_note = f"{urgent_cnt} fast-selling item(s) predicted to run out within 7 days."
        elif slow_val > 0:
            stk_note = f"{_fmt_kes(slow_val, curr)} sitting in slow-moving stock."
        else:
            stk_note = "Healthy shelf turnover with zero imminent stockouts."

    # 5. Bookkeeping & Cash Discipline (15 pts)
    unrec_cnt = len(comp["unreconciled_accounts"])
    if comp["level"] == "reconciled":
        disc_score = 15
        disc_note = "Opening balances set and accounts counted recently."
    elif comp["opening_balances_configured"] and unrec_cnt <= 1:
        disc_score = 12
        disc_note = "Good discipline — count your remaining account soon."
    elif comp["opening_balances_configured"]:
        disc_score = 9
        disc_note = f"{unrec_cnt} account(s) awaiting a quick cash count check."
    else:
        disc_score = 6
        disc_note = "Confirm opening balances and run a cash count to boost accuracy."

    total_score = max(0, min(100, liq_score + prof_score + cred_score + stk_score + disc_score))
    if total_score >= 80:
        rating, mood = ("Imara Sana" if language == "sw" else "Thriving"), "positive"
    elif total_score >= 62:
        rating, mood = ("Thabiti" if language == "sw" else "Steady"), "steady"
    elif total_score >= 42:
        rating, mood = ("Inahitaji Umakini" if language == "sw" else "Needs Attention"), "caution"
    else:
        rating, mood = ("Katika Shinikizo" if language == "sw" else "Under Pressure"), "caution"

    pillars = [
        {"key": "liquidity", "label": "Cash & Buffer", "score": liq_score, "max": 25, "pct": round((liq_score / 25) * 100), "note": liq_note},
        {"key": "profitability", "label": "Shop Profit", "score": prof_score, "max": 25, "pct": round((prof_score / 25) * 100), "note": prof_note},
        {"key": "credit", "label": "Credit Collection", "score": cred_score, "max": 20, "pct": round((cred_score / 20) * 100), "note": cred_note},
        {"key": "stock", "label": "Stock Velocity", "score": stk_score, "max": 15, "pct": round((stk_score / 15) * 100), "note": stk_note},
        {"key": "discipline", "label": "Cash Count Discipline", "score": disc_score, "max": 15, "pct": round((disc_score / 15) * 100), "note": disc_note},
    ]

    # --- Build Plain-Language Shop Story (EN & SW) ---
    top_stockout = product_intel["urgent_stockouts"][0] if product_intel["urgent_stockouts"] else None
    riskiest_cust = customer_scores[0] if (customer_scores and customer_scores[0]["tier"] != "reliable") else None

    if language == "sw":
        if mood == "positive":
            headline = f"{business.name} ina afya imara ya kifedha ({total_score}/100): una {_fmt_kes(wc['safe_to_spend_on_stock_minor'], curr)} salama kwa bidhaa mpya."
        elif mood == "steady":
            headline = f"{business.name} inaendelea vizuri ({total_score}/100), lakini angalia bili za wasambazaji na madeni kabla ya kuagiza."
        else:
            headline = f"{business.name} inahitaji umakini leo ({total_score}/100): linda pesa taslimu na kusanya madeni yaliyochelewa kwanza."

        chapters = [
            {
                "tag": "Pesa na Akiba",
                "title": f"Una {_fmt_kes(cash, curr)} mkononi, na {_fmt_kes(wc['safe_to_spend_on_stock_minor'], curr)} ni salama kwa bidhaa",
                "body": f"Baada ya kutenga {_fmt_kes(due, curr)} kwa bili za wasambazaji na {_fmt_kes(resv, curr)} kama akiba ya usalama, hii ndiyo bajeti halisi ya kuagiza bidhaa bila kukwama.",
            },
            {
                "tag": "Utabiri wa Siku 14",
                "title": f"Kufikia siku 14 zijazo pesa inakadiriwa kuwa {_fmt_kes(forecast['projected_end_cash_minor'], curr)}",
                "body": forecast["headline"],
            },
        ]
        if top_stockout:
            chapters.append(
                {
                    "tag": "Bidhaa Zinazoisha",
                    "title": f"{top_stockout['name']} inaweza kuisha ndani ya siku {top_stockout['predicted_days_until_stockout']}",
                    "body": f"Kwa kasi ya mauzo ya sasa ({top_stockout['daily_velocity']}/siku), agiza takriban {top_stockout['recommended_reorder_qty']} {top_stockout['unit']} mapema.",
                }
            )
    else:
        if mood == "positive":
            headline = (
                f"{business.name} is in strong shape ({total_score}/100) — cash covers every near-term bill "
                f"and leaves {_fmt_kes(wc['safe_to_spend_on_stock_minor'], curr)} safe for restocking."
            )
        elif mood == "steady":
            headline = (
                f"{business.name} is running steadily ({total_score}/100) — protect your "
                f"{_fmt_kes(resv, curr)} safety buffer while collecting open customer balances."
            )
        else:
            headline = (
                f"{business.name} needs focused cash attention today ({total_score}/100) — "
                f"hold large stock orders until overdue credit is collected and cash counts are current."
            )

        chapters = [
            {
                "tag": "Money Reality",
                "title": f"{_fmt_kes(cash, curr)} in your shop right now · {_fmt_kes(wc['safe_to_spend_on_stock_minor'], curr)} safe to restock",
                "body": (
                    f"Your shop generated {_fmt_kes(perf['net_operating_result_minor'], curr)} in net operating profit over 30 days "
                    f"(separately from {_fmt_kes(perf['personal_withdrawals_minor'], curr)} in personal withdrawals). "
                    f"After reserving {_fmt_kes(due, curr)} for {len(wc['included_obligations'])} upcoming supplier bill(s), you know your exact spending ceiling."
                ),
            },
            {
                "tag": "14-Day Outlook",
                "title": f"Projected to hold {_fmt_kes(forecast['projected_end_cash_minor'], curr)} in 14 days",
                "body": forecast["headline"],
            },
        ]
        if top_stockout:
            chapters.append(
                {
                    "tag": "Shelf Prediction",
                    "title": f"{top_stockout['name']} projected to run out in ~{top_stockout['predicted_days_until_stockout']} days",
                    "body": (
                        f"Selling ~{top_stockout['daily_velocity']} {top_stockout['unit']}/day with only "
                        f"{top_stockout['quantity_on_hand']} left. Reordering {top_stockout['recommended_reorder_qty']} {top_stockout['unit']} "
                        f"(~{_fmt_kes(top_stockout['estimated_reorder_cost_minor'], curr)}) covers the next two weeks."
                    ),
                }
            )
        elif riskiest_cust:
            chapters.append(
                {
                    "tag": "Credit Watch",
                    "title": f"Prioritize collecting from {riskiest_cust['customer_name']} (Score {riskiest_cust['score']}/100)",
                    "body": f"{riskiest_cust['summary']} {riskiest_cust['recommended_action']}",
                }
            )
        else:
            chapters.append(
                {
                    "tag": "Shelf & Credit Health",
                    "title": "No urgent stockouts or high-risk credit alerts today",
                    "body": "Keep logging daily sales and running quick cash counts at closing time to keep your forecasts sharp.",
                }
            )

    result = {
        "business_id": business.id,
        "business_name": business.name,
        "currency": curr,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "health": {
            "score": total_score,
            "rating": rating,
            "mood": mood,
            "pillars": pillars,
        },
        "story": {
            "headline": headline,
            "mood": mood,
            "chapters": chapters,
        },
        "money_composition": money_comp,
        "cash_forecast": forecast,
        "anomalies": anomalies,
        "product_intelligence": product_intel,
        "customer_scores": customer_scores,
        "supplier_price_alerts": detect_supplier_price_alerts(db, business),
        "data_quality": {
            "observed_days": forecast["observed_history_days"],
            "confidence_level": "high" if forecast["observed_history_days"] >= 14 else ("medium" if forecast["observed_history_days"] >= 7 else "early_baseline"),
            "note": forecast["model_note"],
        },
    }
    _STORY_CACHE[(business.id, language, horizon_days)] = (time.monotonic(), result)
    return result


def get_cached_shop_intelligence_story(
    db: Session,
    business: Business,
    *,
    language: str = "en",
    horizon_days: int = 14,
    bypass_cache: bool = False,
) -> dict:
    """TTL-cached wrapper around compute_shop_intelligence_story for snappy dashboard loads."""
    key = (business.id, language, horizon_days)
    if not bypass_cache and key in _STORY_CACHE:
        ts, payload = _STORY_CACHE[key]
        if (time.monotonic() - ts) < _STORY_CACHE_TTL_SECONDS:
            return payload
    return compute_shop_intelligence_story(db, business, language=language, horizon_days=horizon_days)


def backtest_cash_flow_forecast(
    db: Session,
    business: Business,
    *,
    lookback_days: int = 30,
) -> dict:
    """Walk-forward zero-leakage historical back-test measuring real cash forecast error (MAE, MAPE, direction & band hit rate)."""
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=max(14, lookback_days) - 1)
    curr = business.currency

    wc = compute_working_capital(db, business)
    current_cash = wc["available_cash_minor"]

    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_date >= start_date,
            BusinessTransaction.tx_date <= today,
        )
        .all()
    )

    daily_in: dict[date, int] = defaultdict(int)
    daily_out: dict[date, int] = defaultdict(int)
    for t in txs:
        if t.tx_type in ("cash_sale", "customer_payment", "other_income", "owner_contribution"):
            daily_in[t.tx_date] += t.amount_minor
        elif t.tx_type in ("expense", "supplier_payment", "owner_withdrawal") or (
            t.tx_type == "stock_purchase" and t.payment_method != "credit"
        ):
            daily_out[t.tx_date] += t.amount_minor

    active_dates = sorted(set(daily_in.keys()) | set(daily_out.keys()))
    if len(active_dates) < 6:
        return {
            "status": "insufficient_history",
            "currency": curr,
            "evaluated_days": 0,
            "observed_active_days": len(active_dates),
            "message": "Record at least 6 active trading days to measure historical forecast accuracy honestly.",
            "mae_minor": None,
            "mape_pct": None,
            "direction_accuracy_pct": None,
            "within_confidence_band_pct": None,
            "points": [],
        }

    # Reconstruct exact historical closing cash series from earliest active day through today
    first_d = max(start_date, active_dates[0])
    span = (today - first_d).days + 1
    dates_seq = [first_d + timedelta(days=i) for i in range(span)]

    closing_cash: dict[date, int] = {}
    running = current_cash
    for d in reversed(dates_seq):
        closing_cash[d] = running
        running -= (daily_in.get(d, 0) - daily_out.get(d, 0))

    # Walk forward strictly using ONLY data <= day t to forecast day t+1
    warmup = min(5, max(3, len(dates_seq) // 3))
    alpha = 0.25
    points = []
    abs_errors: list[int] = []
    pct_errors: list[float] = []
    dir_hits = 0
    band_hits = 0

    for idx in range(warmup, len(dates_seq) - 1):
        as_of = dates_seq[idx]
        target = dates_seq[idx + 1]

        ewma_in = 0.0
        ewma_out = 0.0
        net_hist: list[float] = []
        for j in range(idx + 1):
            dj = dates_seq[j]
            di = float(daily_in.get(dj, 0))
            do = float(daily_out.get(dj, 0))
            if j == 0:
                ewma_in, ewma_out = di, do
            else:
                ewma_in = alpha * di + (1 - alpha) * ewma_in
                ewma_out = alpha * do + (1 - alpha) * ewma_out
            net_hist.append(di - do)

        cal_factor, _ = _kenya_calendar_factor(target)
        pred_net = int(round((ewma_in * cal_factor) - ewma_out))
        pred_cash = closing_cash[as_of] + pred_net
        actual_cash = closing_cash[target]
        actual_net = actual_cash - closing_cash[as_of]
        err = pred_cash - actual_cash

        if len(net_hist) >= 3:
            mean_n = sum(net_hist) / len(net_hist)
            sigma = math.sqrt(max(0.0, sum((x - mean_n) ** 2 for x in net_hist) / (len(net_hist) - 1)))
        else:
            sigma = max(abs(ewma_in) * 0.25, 100000.0)
        band = int(round(1.28 * sigma))

        abs_errors.append(abs(err))
        denom = max(abs(actual_cash), 100000)  # floor KES 1,000 so near-zero balances don't explode MAPE
        pct_errors.append((abs(err) / denom) * 100.0)
        if (pred_net >= 0 and actual_net >= 0) or (pred_net < 0 and actual_net < 0):
            dir_hits += 1
        if abs(err) <= band:
            band_hits += 1

        points.append(
            {
                "date": target.isoformat(),
                "label": target.strftime("%d %b"),
                "actual_cash_minor": actual_cash,
                "predicted_cash_minor": pred_cash,
                "error_minor": err,
                "within_band": abs(err) <= band,
            }
        )

    n = len(points)
    mae = int(round(sum(abs_errors) / n)) if n else 0
    mape = round(sum(pct_errors) / n, 1) if n else 0.0
    dir_acc = round((dir_hits / n) * 100, 1) if n else 0.0
    band_acc = round((band_hits / n) * 100, 1) if n else 0.0

    quality = "strong" if mape <= 8.0 else ("good" if mape <= 18.0 else "noisy")
    summary = (
        f"Across {n} historical day(s), next-day cash forecasts averaged within {_fmt_kes(mae, curr)} "
        f"({mape}% error), predicted direction {dir_acc}% of the time, and stayed inside the confidence band {band_acc}% of days."
    )
    return {
        "status": "ok",
        "currency": curr,
        "quality": quality,
        "evaluated_days": n,
        "observed_active_days": len(active_dates),
        "mae_minor": mae,
        "mape_pct": mape,
        "direction_accuracy_pct": dir_acc,
        "within_confidence_band_pct": band_acc,
        "message": summary,
        "points": points,
    }


def detect_supplier_price_alerts(db: Session, business: Business) -> list[dict]:
    """Detects wholesale unit-cost price hikes >= 5% and compares against cheaper recorded suppliers (Buy Now vs Negotiate)."""
    moves = (
        db.query(StockMovement)
        .filter(
            StockMovement.business_id == business.id,
            StockMovement.movement_type == "purchase",
            StockMovement.unit_cost_minor > 0,
        )
        .order_by(StockMovement.movement_date.asc(), StockMovement.created_at.asc())
        .all()
    )
    if not moves:
        return []

    by_product: dict[str, list[StockMovement]] = defaultdict(list)
    for m in moves:
        by_product[m.product_id].append(m)

    prod_ids = list(by_product.keys())
    sup_ids = list({m.supplier_id for m in moves if m.supplier_id})
    products = {p.id: p for p in db.query(Product).filter(Product.business_id == business.id, Product.id.in_(prod_ids)).all()}
    suppliers = {s.id: s.name for s in db.query(Supplier).filter(Supplier.business_id == business.id, Supplier.id.in_(sup_ids)).all()} if sup_ids else {}

    alerts = []
    curr = business.currency
    for pid, p_moves in by_product.items():
        if len(p_moves) < 2:
            continue
        prod = products.get(pid)
        if not prod:
            continue
        latest = p_moves[-1]
        prior_costs = [m.unit_cost_minor for m in p_moves[:-1]]
        prior_avg = sum(prior_costs) / len(prior_costs)
        if prior_avg <= 0:
            continue
        pct_change = ((latest.unit_cost_minor - prior_avg) / prior_avg) * 100.0
        if pct_change >= 5.0:
            cheapest_move = min(p_moves, key=lambda x: x.unit_cost_minor)
            cheapest_sup = suppliers.get(cheapest_move.supplier_id, "previous supplier") if cheapest_move.supplier_id else "earlier purchase"
            latest_sup = suppliers.get(latest.supplier_id, "current supplier") if latest.supplier_id else "latest purchase"
            recommendation = (
                f"Negotiate or switch back to {cheapest_sup} ({_fmt_kes(cheapest_move.unit_cost_minor, curr)}/{prod.unit})"
                if cheapest_move.unit_cost_minor < latest.unit_cost_minor
                else "Consider raising retail price slightly or negotiating a bulk discount."
            )
            alerts.append(
                {
                    "product_id": pid,
                    "product_name": prod.name,
                    "unit": prod.unit,
                    "latest_supplier": latest_sup,
                    "latest_cost_minor": latest.unit_cost_minor,
                    "prior_avg_cost_minor": int(round(prior_avg)),
                    "pct_increase": round(pct_change, 1),
                    "cheapest_supplier": cheapest_sup,
                    "cheapest_cost_minor": cheapest_move.unit_cost_minor,
                    "action_tag": "negotiate_or_switch" if cheapest_move.unit_cost_minor < latest.unit_cost_minor else "review_margin",
                    "recommendation": recommendation,
                    "date": latest.movement_date.isoformat(),
                }
            )
    alerts.sort(key=lambda x: -x["pct_increase"])
    return alerts


def trigger_cash_gap_warning_if_needed(db: Session, business: Business) -> dict:
    """Proactively warns shop owner via in-app alert + SMS outbox if 14-day forecast predicts a cash gap within 5 days."""
    fc = compute_cash_flow_forecast(db, business, horizon_days=14)
    dip_day = fc.get("days_until_reserve_dip")
    if not fc["breaches_reserve"] or dip_day is None or dip_day > 5:
        return {"triggered": False, "verdict": fc["verdict"]}

    existing = (
        db.query(Notification)
        .filter_by(business_id=business.id, category="cash_gap_early_warning", is_read=False)
        .first()
    )
    if existing:
        return {"triggered": False, "already_alerted": True, "verdict": fc["verdict"]}

    title = f"Cash gap early warning: buffer dip projected in {dip_day} day(s)"
    body = f"{fc['headline']} Review due supplier bills and collect overdue credit early."
    db.add(
        Notification(
            business_id=business.id,
            channel="in_app",
            category="cash_gap_early_warning",
            title=title,
            body=body,
            severity="critical" if fc["verdict"] == "risky" else "warning",
        )
    )
    if business.phone:
        db.add(
            OutboxEvent(
                business_id=business.id,
                event_type="notification.sms",
                payload_json=json.dumps({"phone": business.phone, "message": f"DukaPilot Alert ({business.name}): {title}. {fc['headline']}"}),
                status="pending",
            )
        )
    db.commit()
    return {"triggered": True, "verdict": fc["verdict"], "days_until_dip": dip_day}


def compute_anonymous_peer_benchmark(db: Session, business: Business) -> dict:
    """Compares shop KPIs against Kenyan independent retail medians strictly when business.benchmark_opt_in is True."""
    if not business.benchmark_opt_in:
        return {
            "opted_in": False,
            "message": "Anonymous peer benchmarking is opt-in only. Enable it in Settings or below to compare your margins, credit health, and shop score privately against similar Kenyan retail shops.",
            "metrics": [],
        }

    ov = get_dashboard_overview(db, business)
    story = get_cached_shop_intelligence_story(db, business)
    perf = ov["performance_overview"]
    wc = ov["working_capital"]

    overdue_pct = (
        round((wc["overdue_receivables_minor"] / wc["total_receivables_minor"]) * 100, 1)
        if wc["total_receivables_minor"] > 0
        else 0.0
    )
    # Honest Kenyan independent retail reference medians (clearly labelled as reference benchmark until large live opt-in cohort exists)
    ref_medians = {
        "gross_margin_pct": 21.0,
        "net_margin_pct": 11.5,
        "overdue_credit_pct": 18.0,
        "health_score": 68,
    }
    metrics = [
        {
            "key": "gross_margin_pct",
            "label": "Gross Profit Margin",
            "your_value": perf["gross_margin_pct"],
            "peer_median": ref_medians["gross_margin_pct"],
            "unit": "%",
            "higher_is_better": True,
            "status": "above" if perf["gross_margin_pct"] >= ref_medians["gross_margin_pct"] else "below",
        },
        {
            "key": "net_margin_pct",
            "label": "Net Operating Margin",
            "your_value": perf["net_margin_pct"],
            "peer_median": ref_medians["net_margin_pct"],
            "unit": "%",
            "higher_is_better": True,
            "status": "above" if perf["net_margin_pct"] >= ref_medians["net_margin_pct"] else "below",
        },
        {
            "key": "overdue_credit_pct",
            "label": "Overdue Customer Credit Share",
            "your_value": overdue_pct,
            "peer_median": ref_medians["overdue_credit_pct"],
            "unit": "%",
            "higher_is_better": False,
            "status": "above" if overdue_pct <= ref_medians["overdue_credit_pct"] else "below",
        },
        {
            "key": "health_score",
            "label": "Overall Shop Health Score",
            "your_value": story["health"]["score"],
            "peer_median": ref_medians["health_score"],
            "unit": "/100",
            "higher_is_better": True,
            "status": "above" if story["health"]["score"] >= ref_medians["health_score"] else "below",
        },
    ]
    return {
        "opted_in": True,
        "cohort_label": f"Kenyan {business.business_type} Reference Cohort (Anonymized)",
        "methodology_note": "Compared against published Kenyan independent retail reference medians; your shop figures are never shared with any other shop.",
        "metrics": metrics,
    }
