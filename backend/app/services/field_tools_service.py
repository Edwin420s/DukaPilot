"""High-speed daily shopkeeper toolkit: Quick-Sell POS basket checkout, Kenyan M-Pesa SMS & CSV statement parser,
WhatsApp customer reminders, ML-driven supplier order builder, 2-minute Daily Close ritual, goals/streaks,
staff accountability, RLS-safe multi-branch rollup, and Kenya KRA Turnover Tax / eTIMS-friendly exports.
"""

import csv
import io
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.database import clear_tenant_context, set_tenant_context
from app.models.entities import (
    Business,
    BusinessTransaction,
    Customer,
    FinancialAccount,
    Membership,
    MpesaTransaction,
    OutboxEvent,
    Product,
    Reconciliation,
    StockMovement,
    Supplier,
    User,
)
from app.services.analytics_service import get_dashboard_overview
from app.services.audit_service import record_audit
from app.services.customer_service import compute_customer_summary
from app.services.ml_forecasting_service import (
    compute_product_demand_and_abc_matrix,
    detect_supplier_price_alerts,
    get_cached_shop_intelligence_story,
    invalidate_story_cache,
)
from app.services.transaction_service import record_business_transaction, serialize_transaction


def _fmt_money(minor: int, currency: str = "KES") -> str:
    sign = "-" if minor < 0 else ""
    amt = abs(minor) / 100
    if abs(minor) % 100 == 0:
        return f"{sign}{currency} {amt:,.0f}"
    return f"{sign}{currency} {amt:,.2f}"


def _normalize_wa_phone(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        return "254" + digits[1:]
    if len(digits) == 9 and digits[0] in ("7", "1"):
        return "254" + digits
    return digits


def _wa_link(phone: str, text: str) -> str:
    msisdn = _normalize_wa_phone(phone)
    encoded = quote(text)
    if msisdn:
        return f"https://wa.me/{msisdn}?text={encoded}"
    return f"https://wa.me/?text={encoded}"


def _parse_major_str_to_minor(raw: str) -> int:
    cleaned = re.sub(r"[^0-9.\-]", "", (raw or "").strip())
    if not cleaned:
        return 0
    try:
        val = Decimal(cleaned)
        return int((val * 100).quantize(Decimal("1")))
    except (InvalidOperation, ValueError):
        return 0


# ============================================================================
# 1. QUICK-SELL POS MULTI-ITEM BASKET CHECKOUT (Atomic Double-Entry + Stock Lock)
# ============================================================================

def checkout_pos_basket(
    db: Session,
    *,
    business: Business,
    user_id: str,
    user_role: str,
    payload,
) -> dict:
    """Checks out a multi-item counter basket atomically: all items succeed with stock locks, or none commit."""
    tx_type = "credit_sale" if payload.payment_method == "credit" else "cash_sale"
    if tx_type == "credit_sale" and not payload.customer_id:
        raise HTTPException(status_code=422, detail="Please choose a customer for a credit basket sale.")

    subtotal_minor = sum(item.quantity * item.unit_price_minor for item in payload.items)
    if payload.discount_minor >= subtotal_minor:
        raise HTTPException(status_code=422, detail="Discount cannot equal or exceed the basket subtotal.")

    net_total_minor = subtotal_minor - payload.discount_minor
    basket_ref = f"POS-{datetime.now(timezone.utc).strftime('%H%M%S')}"
    today = datetime.now(timezone.utc).date()

    # Distribute optional basket discount proportionally across lines so total posted == exact net_total_minor
    remaining_discount = payload.discount_minor
    created_txs = []
    receipt_lines = []

    try:
        for idx, item in enumerate(payload.items):
            line_gross = item.quantity * item.unit_price_minor
            if idx == len(payload.items) - 1:
                line_disc = remaining_discount
            else:
                line_disc = int(round((line_gross / subtotal_minor) * payload.discount_minor)) if subtotal_minor > 0 else 0
                line_disc = min(line_disc, remaining_discount, max(0, line_gross - 1))
            remaining_discount -= line_disc
            line_net = line_gross - line_disc

            prod = None
            if item.product_id:
                prod = db.query(Product).filter_by(id=item.product_id, business_id=business.id).first()
                if not prod:
                    raise HTTPException(status_code=404, detail=f"Product '{item.product_id}' not found.")

            item_name = prod.name if prod else (item.label.strip() or "Counter Item")
            desc = f"{item_name} x{item.quantity}" + (f" ({payload.notes})" if payload.notes else "")
            op_id = f"{payload.client_operation_id}-{idx}" if payload.client_operation_id else None

            tx = record_business_transaction(
                db,
                business=business,
                user_id=user_id,
                user_role=user_role,
                payload=SimpleNamespace(
                    tx_type=tx_type,
                    amount_minor=line_net,
                    tx_date=today,
                    payment_method=payload.payment_method,
                    account_id=payload.account_id,
                    counter_account_id=None,
                    expense_category_id=None,
                    customer_id=payload.customer_id,
                    credit_sale_id=None,
                    supplier_id=None,
                    supplier_invoice_id=None,
                    product_id=prod.id if prod else None,
                    quantity=item.quantity if prod else None,
                    unit_cost_minor=None,
                    due_date=payload.due_date,
                    invoice_number=None,
                    mpesa_reference=payload.mpesa_reference if idx == 0 else None,
                    verification_status="manually_recorded" if (payload.payment_method == "mpesa" and payload.mpesa_reference) else "confirmed",
                    description=desc[:500],
                    reference=f"{basket_ref}-{idx + 1}",
                    source="pos_quick_sell",
                    client_operation_id=op_id,
                ),
                commit=False,
            )
            created_txs.append(tx)
            receipt_lines.append(
                {
                    "transaction_id": tx.id,
                    "item_name": item_name,
                    "quantity": item.quantity,
                    "unit_price_minor": item.unit_price_minor,
                    "line_total_minor": line_net,
                }
            )

        record_audit(
            db,
            business_id=business.id,
            actor_user_id=user_id,
            action="pos.basket.checked_out",
            resource_type="pos_basket",
            resource_id=basket_ref,
            detail=f"items={len(receipt_lines)}; total_minor={net_total_minor}; method={payload.payment_method}",
        )
        db.commit()
        invalidate_story_cache(business.id)
    except Exception:
        db.rollback()
        raise

    curr = business.currency
    receipt_text = (
        f"Receipt — {business.name}\n"
        f"Ref: {basket_ref} | Date: {today.isoformat()}\n"
        + "\n".join(f"- {ln['item_name']} x{ln['quantity']}: {_fmt_money(ln['line_total_minor'], curr)}" for ln in receipt_lines)
        + (f"\nDiscount: -{_fmt_money(payload.discount_minor, curr)}" if payload.discount_minor > 0 else "")
        + f"\nTotal ({payload.payment_method.upper()}): {_fmt_money(net_total_minor, curr)}\nThank you for shopping with us!"
    )

    cust_phone = ""
    if payload.customer_id:
        c = db.query(Customer).filter_by(id=payload.customer_id, business_id=business.id).first()
        if c:
            cust_phone = c.phone

    return {
        "basket_reference": basket_ref,
        "date": today.isoformat(),
        "currency": curr,
        "payment_method": payload.payment_method,
        "mpesa_reference": payload.mpesa_reference or "",
        "subtotal_minor": subtotal_minor,
        "discount_minor": payload.discount_minor,
        "total_minor": net_total_minor,
        "items": receipt_lines,
        "transactions": [serialize_transaction(db, t) for t in created_txs],
        "receipt_text": receipt_text,
        "whatsapp_receipt_url": _wa_link(cust_phone, receipt_text),
    }


# ============================================================================
# 2. KENYAN M-PESA SMS PARSER & M-PESA STATEMENT CSV BULK ONBOARDING IMPORT
# ============================================================================

_MPESA_CODE_RE = re.compile(r"\b([A-Z0-9]{10})\b")
_MPESA_AMOUNT_RE = re.compile(r"(?:Ksh|KES|KSh)\.?\s*([0-9,]+(?:\.[0-9]{1,2})?)", re.IGNORECASE)
_MPESA_DATE_RE = re.compile(r"\bon\s+(\d{1,2})/(\d{1,2})/(\d{2,4})\b", re.IGNORECASE)
_MPESA_PHONE_RE = re.compile(r"\b((?:\+?254|0)[17]\d{8})\b")


def parse_mpesa_sms(db: Session, *, business: Business, sms_text: str) -> dict:
    """Parses genuine Safaricom Kenyan M-Pesa SMS messages into structured ready-to-confirm transaction drafts."""
    raw = (sms_text or "").strip()
    upper = raw.upper()

    # Extract 10-character alphanumeric Safaricom code (typically first token before 'Confirmed')
    code_match = re.match(r"^\s*([A-Z0-9]{10})\s+CONFIRMED", upper)
    if not code_match:
        for m in _MPESA_CODE_RE.finditer(upper):
            tok = m.group(1)
            if any(ch.isalpha() for ch in tok) and any(ch.isdigit() for ch in tok):
                code_match = m
                break
    receipt_code = code_match.group(1) if code_match else ""

    # First Ksh amount is transaction amount (subsequent amounts are M-Pesa balance / transaction cost)
    amt_match = _MPESA_AMOUNT_RE.search(raw)
    amount_minor = _parse_major_str_to_minor(amt_match.group(1)) if amt_match else 0

    if not amount_minor:
        raise HTTPException(
            status_code=422,
            detail="Could not find a Ksh/KES amount in this message. Paste the full Safaricom M-Pesa confirmation SMS.",
        )

    # Parse date (DD/MM/YY or DD/MM/YYYY)
    tx_date = datetime.now(timezone.utc).date()
    dm = _MPESA_DATE_RE.search(raw)
    if dm:
        dd, mm, yy = int(dm.group(1)), int(dm.group(2)), int(dm.group(3))
        if yy < 100:
            yy += 2000
        try:
            tx_date = date(yy, mm, dd)
        except ValueError:
            pass

    phone_match = _MPESA_PHONE_RE.search(raw)
    phone = phone_match.group(1) if phone_match else ""

    # Determine direction & counterparty
    low = raw.lower()
    is_inflow = any(k in low for k in ("you have received", "received ksh", "received kes", "paid to your till", "credited to"))
    is_withdraw = "withdraw" in low or "withdrawn" in low
    is_paid_to = "paid to " in low or "sent to " in low

    counterparty = ""
    if is_inflow:
        m_cp = re.search(r"from\s+([A-Za-z0-9\s.&'-]{2,60}?)(?:\s+(?:\+?254|0)[17]\d{8}|\s+on\s+\d|\.)", raw, re.IGNORECASE)
        if m_cp:
            counterparty = m_cp.group(1).strip()
    elif is_paid_to:
        m_cp = re.search(r"(?:paid|sent)\s+to\s+([A-Za-z0-9\s.&'-]{2,60}?)(?:\s+(?:for\s+account|on\s+\d|(?:\+?254|0)[17]\d{8})|\.)", raw, re.IGNORECASE)
        if m_cp:
            counterparty = m_cp.group(1).strip()
    elif is_withdraw:
        m_cp = re.search(r"from\s+([A-Za-z0-9\s.&'-]{2,60}?)(?:\s+on\s+\d|\.)", raw, re.IGNORECASE)
        if m_cp:
            counterparty = m_cp.group(1).strip()

    # Auto-match existing customer or supplier in this shop
    matched_customer = None
    matched_supplier = None
    norm_phone = _normalize_wa_phone(phone)

    if is_inflow:
        customers = db.query(Customer).filter_by(business_id=business.id, is_active=True).all()
        for c in customers:
            if (norm_phone and _normalize_wa_phone(c.phone) == norm_phone) or (
                counterparty and counterparty.lower() in c.name.lower()
            ):
                matched_customer = c
                break
    elif is_paid_to:
        suppliers = db.query(Supplier).filter_by(business_id=business.id, is_active=True).all()
        for s in suppliers:
            if (norm_phone and _normalize_wa_phone(s.phone) == norm_phone) or (
                counterparty and counterparty.lower() in s.name.lower()
            ):
                matched_supplier = s
                break

    if is_inflow:
        if matched_customer:
            c_sum = compute_customer_summary(db, business.id, matched_customer)
            suggested_type = "customer_payment" if c_sum["outstanding_balance_minor"] > 0 else "cash_sale"
        else:
            suggested_type = "cash_sale"
        description = f"M-Pesa received from {counterparty or phone or 'customer'}"
    elif is_withdraw:
        suggested_type = "account_transfer"
        description = f"M-Pesa cash withdrawal ({counterparty or 'Agent'})"
    elif matched_supplier:
        suggested_type = "supplier_payment"
        description = f"M-Pesa paid to supplier {matched_supplier.name}"
    else:
        suggested_type = "expense"
        description = f"M-Pesa paid to {counterparty or phone or 'payee'}"

    duplicate_exists = False
    if receipt_code:
        duplicate_exists = (
            db.query(MpesaTransaction)
            .filter_by(business_id=business.id, mpesa_receipt=receipt_code)
            .first()
            is not None
        )

    return {
        "mpesa_receipt": receipt_code,
        "amount_minor": amount_minor,
        "currency": business.currency,
        "direction": "inflow" if is_inflow else ("transfer" if is_withdraw else "outflow"),
        "suggested_tx_type": suggested_type,
        "payment_method": "mpesa",
        "tx_date": tx_date.isoformat(),
        "counterparty_name": counterparty,
        "phone_number": phone,
        "matched_customer_id": matched_customer.id if matched_customer else None,
        "matched_customer_name": matched_customer.name if matched_customer else None,
        "matched_supplier_id": matched_supplier.id if matched_supplier else None,
        "matched_supplier_name": matched_supplier.name if matched_supplier else None,
        "description": description[:240],
        "verification_status": "customer_confirmed" if receipt_code else "manually_recorded",
        "duplicate_receipt_warning": duplicate_exists,
        "confidence": "high" if (receipt_code and amount_minor > 0) else "medium",
    }


def _parse_mpesa_statement_rows(csv_content: str) -> list[dict]:
    """Parses Safaricom M-Pesa statement CSV columns cleanly into normalized candidate transactions."""
    reader = csv.DictReader(io.StringIO(csv_content.strip()))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="CSV appears empty or missing header row.")

    rows = []
    for idx, raw in enumerate(reader, start=2):
        # Case-insensitive column lookup across common Safaricom Till/Personal statement formats
        norm = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        receipt = (
            norm.get("receipt no.")
            or norm.get("receipt no")
            or norm.get("receipt")
            or norm.get("transaction id")
            or ""
        ).upper()
        details = norm.get("details") or norm.get("description") or norm.get("other party info") or ""
        date_raw = norm.get("completion time") or norm.get("initiation time") or norm.get("date") or ""
        paid_in = _parse_major_str_to_minor(norm.get("paid in") or norm.get("credit") or "")
        withdrawn = abs(_parse_major_str_to_minor(norm.get("withdrawn") or norm.get("debit") or ""))

        if paid_in <= 0 and withdrawn <= 0:
            continue

        parsed_date = datetime.now(timezone.utc).date()
        if date_raw:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%d-%m-%Y"):
                try:
                    parsed_date = datetime.strptime(date_raw[:19].strip(), fmt).date()
                    break
                except ValueError:
                    continue

        if paid_in > 0:
            tx_type = "cash_sale"
            amount_minor = paid_in
        else:
            low_d = details.lower()
            tx_type = "expense" if "charge" in low_d or "bill" in low_d or "paybill" in low_d else "stock_purchase"
            amount_minor = withdrawn

        rows.append(
            {
                "row_number": idx,
                "mpesa_receipt": receipt,
                "tx_date": parsed_date.isoformat(),
                "details": details[:250] or ("M-Pesa inflow" if paid_in > 0 else "M-Pesa outflow"),
                "suggested_tx_type": tx_type,
                "amount_minor": amount_minor,
                "direction": "inflow" if paid_in > 0 else "outflow",
            }
        )
    return rows


def preview_mpesa_statement_csv(db: Session, *, business: Business, csv_content: str) -> dict:
    rows = _parse_mpesa_statement_rows(csv_content)
    existing_receipts = {
        r[0]
        for r in db.query(MpesaTransaction.mpesa_receipt).filter_by(business_id=business.id).all()
        if r[0]
    }
    inflow_total = 0
    outflow_total = 0
    dup_count = 0
    for r in rows:
        is_dup = bool(r["mpesa_receipt"] and r["mpesa_receipt"] in existing_receipts)
        r["already_imported"] = is_dup
        if is_dup:
            dup_count += 1
        elif r["direction"] == "inflow":
            inflow_total += r["amount_minor"]
        else:
            outflow_total += r["amount_minor"]

    return {
        "total_rows": len(rows),
        "new_rows": len(rows) - dup_count,
        "duplicate_rows": dup_count,
        "new_inflow_minor": inflow_total,
        "new_outflow_minor": outflow_total,
        "currency": business.currency,
        "preview": rows[:50],
    }


def commit_mpesa_statement_csv(
    db: Session,
    *,
    business: Business,
    user_id: str,
    user_role: str,
    csv_content: str,
    account_id: str | None = None,
) -> dict:
    rows = _parse_mpesa_statement_rows(csv_content)
    existing_receipts = {
        r[0]
        for r in db.query(MpesaTransaction.mpesa_receipt).filter_by(business_id=business.id).all()
        if r[0]
    }
    mpesa_acc_id = account_id
    if not mpesa_acc_id:
        acc = db.query(FinancialAccount).filter_by(business_id=business.id, code="1010").first()
        mpesa_acc_id = acc.id if acc else None

    imported = 0
    skipped_duplicates = 0
    errors = []
    for r in rows:
        rcpt = r["mpesa_receipt"]
        if rcpt and rcpt in existing_receipts:
            skipped_duplicates += 1
            continue
        try:
            record_business_transaction(
                db,
                business=business,
                user_id=user_id,
                user_role=user_role,
                payload=SimpleNamespace(
                    tx_type=r["suggested_tx_type"],
                    amount_minor=r["amount_minor"],
                    tx_date=date.fromisoformat(r["tx_date"]),
                    payment_method="mpesa",
                    account_id=mpesa_acc_id,
                    counter_account_id=None,
                    expense_category_id=None,
                    customer_id=None,
                    credit_sale_id=None,
                    supplier_id=None,
                    supplier_invoice_id=None,
                    product_id=None,
                    quantity=None,
                    unit_cost_minor=None,
                    due_date=None,
                    invoice_number=None,
                    mpesa_reference=rcpt or None,
                    verification_status="customer_confirmed",
                    description=r["details"],
                    reference=rcpt or None,
                    source="mpesa_statement_csv",
                    client_operation_id=f"mpcsv-{rcpt}" if rcpt else None,
                ),
                commit=True,
            )
            if rcpt:
                existing_receipts.add(rcpt)
            imported += 1
        except HTTPException as exc:
            db.rollback()
            errors.append({"row": r["row_number"], "error": str(exc.detail)})

    invalidate_story_cache(business.id)
    return {
        "imported_count": imported,
        "skipped_duplicates": skipped_duplicates,
        "error_count": len(errors),
        "errors": errors[:20],
    }


# ============================================================================
# 3. ONE-TAP WHATSAPP CUSTOMER REMINDERS & SMART SUPPLIER RESTOCK ORDERS
# ============================================================================

def build_whatsapp_customer_reminder(
    db: Session,
    *,
    business: Business,
    customer_id: str,
    language: str = "en",
) -> dict:
    cust = db.query(Customer).filter_by(id=customer_id, business_id=business.id).first()
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found.")
    summary = compute_customer_summary(db, business.id, cust)
    mpesa_acc = db.query(FinancialAccount).filter_by(business_id=business.id, code="1010").first()
    till_hint = f" ({mpesa_acc.account_ref})" if (mpesa_acc and mpesa_acc.account_ref) else ""

    owed = _fmt_money(summary["outstanding_balance_minor"], business.currency)
    overdue = _fmt_money(summary["overdue_balance_minor"], business.currency)

    if language == "sw":
        msg = (
            f"Habari {cust.name}, huu ni ukumbusho wa kirafiki kutoka {business.name}. "
            f"Salio lako la mkopo ni {owed}"
            + (f" ({overdue} imepita tarehe ya kulipa)" if summary["overdue_balance_minor"] > 0 else "")
            + f". Unaweza kulipa kwa M-Pesa{till_hint} au dukani. Asante sana kwa biashara yako!"
        )
    else:
        msg = (
            f"Hello {cust.name}, friendly reminder from {business.name}: "
            f"your current shop credit balance is {owed}"
            + (f" ({overdue} overdue)" if summary["overdue_balance_minor"] > 0 else "")
            + f". You can settle via M-Pesa{till_hint} or at the counter. Thank you for your continued support!"
        )

    return {
        "customer_id": cust.id,
        "customer_name": cust.name,
        "phone": cust.phone,
        "outstanding_minor": summary["outstanding_balance_minor"],
        "overdue_minor": summary["overdue_balance_minor"],
        "message": msg,
        "whatsapp_url": _wa_link(cust.phone, msg),
    }


def build_suggested_supplier_orders(
    db: Session,
    *,
    business: Business,
    language: str = "en",
) -> dict:
    """Groups ML-predicted urgent/low-stock restocks by lowest-cost historical supplier with ready WhatsApp order drafts."""
    prod_intel = compute_product_demand_and_abc_matrix(db, business)
    price_alerts = detect_supplier_price_alerts(db, business)
    story = get_cached_shop_intelligence_story(db, business)
    safe_budget = story["cash_forecast"]["current_cash_minor"]
    ov = get_dashboard_overview(db, business)
    safe_to_spend = ov["working_capital"]["safe_to_spend_on_stock_minor"]

    # Pick urgent stockouts + low-stock items that actually have a positive recommended reorder qty
    candidates = [
        item
        for item in prod_intel["items"]
        if item["is_urgent_stockout"] or item["quantity_on_hand"] <= item["low_stock_threshold"]
    ]

    # Lookup cheapest historical supplier per product from StockMovement(purchase)
    prod_ids = [c["product_id"] for c in candidates]
    purchase_moves = (
        db.query(StockMovement)
        .filter(
            StockMovement.business_id == business.id,
            StockMovement.movement_type == "purchase",
            StockMovement.product_id.in_(prod_ids) if prod_ids else False,
        )
        .all()
        if prod_ids
        else []
    )
    best_sup_for_prod: dict[str, tuple[str | None, int]] = {}
    for mv in purchase_moves:
        if not mv.supplier_id or mv.unit_cost_minor <= 0:
            continue
        cur = best_sup_for_prod.get(mv.product_id)
        if cur is None or mv.unit_cost_minor < cur[1]:
            best_sup_for_prod[mv.product_id] = (mv.supplier_id, mv.unit_cost_minor)

    suppliers_map = {
        s.id: s
        for s in db.query(Supplier).filter_by(business_id=business.id, is_active=True).all()
    }

    grouped: dict[str, list[dict]] = defaultdict(list)
    for item in candidates:
        qty = item["recommended_reorder_qty"] if item["recommended_reorder_qty"] > 0 else max(5, item["low_stock_threshold"] * 2)
        sup_id, best_cost = best_sup_for_prod.get(item["product_id"], (None, 0))
        prod_row = db.get(Product, item["product_id"])
        unit_cost = best_cost if best_cost > 0 else (prod_row.purchase_cost_minor if prod_row else 0)
        line_est = qty * unit_cost
        key = sup_id or "__unassigned__"
        grouped[key].append(
            {
                "product_id": item["product_id"],
                "product_name": item["name"],
                "unit": item["unit"],
                "quantity_on_hand": item["quantity_on_hand"],
                "predicted_days_left": item["predicted_days_until_stockout"],
                "order_qty": qty,
                "unit_cost_minor": unit_cost,
                "estimated_cost_minor": line_est,
            }
        )

    orders = []
    grand_total = 0
    curr = business.currency
    for sup_key, lines in grouped.items():
        sup = suppliers_map.get(sup_key)
        sup_name = sup.name if sup else "General Wholesaler (Assign Supplier)"
        sup_phone = sup.phone if sup else ""
        order_total = sum(ln["estimated_cost_minor"] for ln in lines)
        grand_total += order_total

        lines_txt = "\n".join(
            f"- {ln['product_name']}: {ln['order_qty']} {ln['unit']} (est. {_fmt_money(ln['unit_cost_minor'], curr)}/{ln['unit']})"
            for ln in lines
        )
        if language == "sw":
            wa_msg = (
                f"Habari {sup_name}, hili ni agizo la bidhaa kutoka {business.name} ({business.location}):\n"
                f"{lines_txt}\n"
                f"Makadirio ya jumla: {_fmt_money(order_total, curr)}. Tafadhali thibitisha upatikanaji na bei ya leo."
            )
        else:
            wa_msg = (
                f"Hello {sup_name}, restock order request from {business.name} ({business.location}):\n"
                f"{lines_txt}\n"
                f"Estimated total: {_fmt_money(order_total, curr)}. Please confirm today's wholesale pricing & delivery time."
            )

        orders.append(
            {
                "supplier_id": sup.id if sup else None,
                "supplier_name": sup_name,
                "supplier_phone": sup_phone,
                "items_count": len(lines),
                "estimated_total_minor": order_total,
                "fits_safe_to_spend": order_total <= safe_to_spend,
                "items": lines,
                "whatsapp_message": wa_msg,
                "whatsapp_url": _wa_link(sup_phone, wa_msg),
            }
        )

    orders.sort(key=lambda o: -o["estimated_total_minor"])
    return {
        "currency": curr,
        "safe_to_spend_minor": safe_to_spend,
        "available_cash_minor": safe_budget,
        "total_suggested_order_minor": grand_total,
        "all_fit_safe_budget": grand_total <= safe_to_spend,
        "orders": orders,
        "price_alerts": price_alerts,
    }


# ============================================================================
# 4. GUIDED 2-MINUTE DAILY CLOSE RITUAL & EVENING OWNER SUMMARY
# ============================================================================

def get_daily_close_summary(db: Session, *, business: Business, language: str = "en") -> dict:
    """Powers the calm 2-minute closing ritual: today's totals, expected till balances, tomorrow's priorities & WhatsApp summary."""
    today = datetime.now(timezone.utc).date()
    curr = business.currency
    ov = get_dashboard_overview(db, business)
    story = get_cached_shop_intelligence_story(db, business, language=language)
    staff = get_staff_accountability(db, business=business, days=1)

    fin = ov["financial_overview"]
    today_stats = ov["today"]
    wc = ov["working_capital"]

    # Check which payment accounts were already reconciled today
    today_recons = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.business_id == business.id,
            Reconciliation.reconciliation_date == today,
            Reconciliation.status == "completed",
        )
        .all()
    )
    reconciled_ids = {r.account_id for r in today_recons}

    accounts_checklist = [
        {
            "account_id": a["account_id"],
            "name": a["name"],
            "account_type": a["account_type"],
            "expected_balance_minor": a["balance_minor"],
            "reconciled_today": a["account_id"] in reconciled_ids,
        }
        for a in fin["payment_accounts"]
    ]

    tomorrow_priorities = []
    if wc["included_obligations"]:
        b0 = wc["included_obligations"][0]
        tomorrow_priorities.append(
            f"Supplier bill: {b0['supplier_name']} ({_fmt_money(b0['unpaid_minor'], curr)}) due {b0['due_date']}."
        )
    if story["product_intelligence"]["urgent_stockouts"]:
        s0 = story["product_intelligence"]["urgent_stockouts"][0]
        tomorrow_priorities.append(
            f"Restock {s0['name']} (~{s0['predicted_days_until_stockout']}d left, order ~{s0['recommended_reorder_qty']} {s0['unit']})."
        )
    if wc["overdue_receivables_minor"] > 0:
        tomorrow_priorities.append(
            f"Follow up {_fmt_money(wc['overdue_receivables_minor'], curr)} in overdue customer credit."
        )
    if not tomorrow_priorities:
        tomorrow_priorities.append("All balances, stock, and supplier bills look calm for tomorrow!")

    if language == "sw":
        wa_summary = (
            f"Muhtasari wa Kufunga Duka — {business.name} ({today.isoformat()})\n"
            f"• Pesa iliyoingia leo: {_fmt_money(today_stats['money_received_minor'], curr)}\n"
            f"• Matumizi/Mzigo leo: {_fmt_money(today_stats['money_spent_minor'], curr)}\n"
            f"• Matumizi binafsi: {_fmt_money(today_stats['personal_withdrawals_minor'], curr)}\n"
            f"• Jumla ya Cash & M-Pesa sasa: {_fmt_money(wc['available_cash_minor'], curr)}\n"
            f"• Salama kutumia kwa mzigo: {_fmt_money(wc['safe_to_spend_on_stock_minor'], curr)}\n"
            f"• Afya ya Duka: {story['health']['score']}/100 ({story['health']['rating']})\n"
            f"Vipaumbele vya kesho:\n" + "\n".join(f"- {p}" for p in tomorrow_priorities)
        )
    else:
        wa_summary = (
            f"Daily Close Summary — {business.name} ({today.isoformat()})\n"
            f"• Money received today: {_fmt_money(today_stats['money_received_minor'], curr)}\n"
            f"• Shop spend today: {_fmt_money(today_stats['money_spent_minor'], curr)}\n"
            f"• Personal withdrawals: {_fmt_money(today_stats['personal_withdrawals_minor'], curr)}\n"
            f"• Actual Cash & M-Pesa now: {_fmt_money(wc['available_cash_minor'], curr)}\n"
            f"• Safe to spend on stock: {_fmt_money(wc['safe_to_spend_on_stock_minor'], curr)}\n"
            f"• Shop Health Score: {story['health']['score']}/100 ({story['health']['rating']})\n"
            f"Tomorrow's focus:\n" + "\n".join(f"- {p}" for p in tomorrow_priorities)
        )

    return {
        "date": today.isoformat(),
        "currency": curr,
        "today": today_stats,
        "available_cash_minor": wc["available_cash_minor"],
        "safe_to_spend_minor": wc["safe_to_spend_on_stock_minor"],
        "health": story["health"],
        "accounts_checklist": accounts_checklist,
        "all_reconciled_today": all(a["reconciled_today"] for a in accounts_checklist) if accounts_checklist else True,
        "staff_today": staff["members"],
        "tomorrow_priorities": tomorrow_priorities,
        "summary_text": wa_summary,
        "whatsapp_summary_url": _wa_link(business.phone, wa_summary),
    }


def dispatch_daily_close_summary(
    db: Session,
    *,
    business: Business,
    user_id: str,
    payload,
) -> dict:
    close_data = get_daily_close_summary(db, business=business, language=payload.language)
    queued_channel = None
    if payload.channel == "sms":
        phone = payload.recipient_phone.strip() or business.phone
        if not phone:
            raise HTTPException(status_code=422, detail="Enter a phone number to queue the SMS summary.")
        db.add(
            OutboxEvent(
                business_id=business.id,
                event_type="notification.sms",
                payload_json=json.dumps({"phone": phone, "message": close_data["summary_text"][:450]}),
                status="pending",
            )
        )
        queued_channel = "sms"
    elif payload.channel == "email":
        email = payload.recipient_email.strip() or business.email
        if not email:
            raise HTTPException(status_code=422, detail="Enter an email address to queue the summary.")
        db.add(
            OutboxEvent(
                business_id=business.id,
                event_type="notification.email",
                payload_json=json.dumps(
                    {
                        "email": email,
                        "subject": f"Daily Close Summary — {business.name} ({close_data['date']})",
                        "body": close_data["summary_text"],
                    }
                ),
                status="pending",
            )
        )
        queued_channel = "email"

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="daily_close.summary.generated",
        resource_type="daily_close",
        resource_id=close_data["date"],
        detail=f"channel={payload.channel}",
    )
    db.commit()
    return {
        "status": "queued" if queued_channel else "ready",
        "channel": payload.channel,
        "whatsapp_summary_url": _wa_link(payload.recipient_phone or business.phone, close_data["summary_text"]),
        "summary_text": close_data["summary_text"],
    }


# ============================================================================
# 5. GOALS, RECORDING STREAKS & HABIT NUDGES
# ============================================================================

def get_shop_goals_and_streaks(db: Session, *, business: Business) -> dict:
    today = datetime.now(timezone.utc).date()
    week_start = today - timedelta(days=today.weekday())  # Monday of current week
    lookback = today - timedelta(days=60)

    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_date >= lookback,
            BusinessTransaction.tx_date <= today,
        )
        .all()
    )
    active_days = sorted({t.tx_date for t in txs})
    recorded_today = today in active_days

    # Calculate consecutive recording streak ending today (or yesterday if shop hasn't opened yet today)
    streak = 0
    cursor = today if recorded_today else (today - timedelta(days=1))
    day_set = set(active_days)
    while cursor in day_set:
        streak += 1
        cursor -= timedelta(days=1)

    # Longest streak in last 60 days
    longest = 0
    run = 0
    prev_d: date | None = None
    for d in active_days:
        if prev_d and (d - prev_d).days == 1:
            run += 1
        else:
            run = 1
        longest = max(longest, run)
        prev_d = d

    # This week's sales & net operating profit
    ov_week = get_dashboard_overview(db, business, period_start=week_start, period_end=today)
    week_sales = ov_week["performance_overview"]["total_revenue_minor"]
    week_profit = ov_week["performance_overview"]["net_operating_result_minor"]

    sales_goal = int(business.weekly_sales_goal_minor or 0)
    profit_goal = int(business.weekly_profit_goal_minor or 0)

    sales_pct = round(min(100.0, (week_sales / sales_goal) * 100), 1) if sales_goal > 0 else None
    profit_pct = round(min(100.0, (max(0, week_profit) / profit_goal) * 100), 1) if profit_goal > 0 else None

    if not recorded_today:
        nudge = "No sales or expenses logged yet today — record your first entry in 5 seconds to keep your streak alive!"
    elif sales_goal > 0 and week_sales >= sales_goal:
        nudge = f"Milestone reached! You passed your weekly sales goal of {_fmt_money(sales_goal, business.currency)}."
    elif streak >= 7:
        nudge = f"Great consistency — {streak} straight days of clean bookkeeping!"
    else:
        nudge = f"{streak}-day recording streak active. Close the day with a quick cash count to keep numbers sharp."

    return {
        "currency": business.currency,
        "week_start": week_start.isoformat(),
        "recorded_today": recorded_today,
        "current_streak_days": streak,
        "longest_streak_days": longest,
        "week_sales_minor": week_sales,
        "weekly_sales_goal_minor": sales_goal,
        "sales_goal_pct": sales_pct,
        "week_profit_minor": week_profit,
        "weekly_profit_goal_minor": profit_goal,
        "profit_goal_pct": profit_pct,
        "nudge": nudge,
    }


# ============================================================================
# 6. STAFF / CASHIER ACCOUNTABILITY & MULTI-BRANCH ROLLUP (RLS-SAFE)
# ============================================================================

def get_staff_accountability(db: Session, *, business: Business, days: int = 30) -> dict:
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=max(1, days) - 1)

    memberships = db.query(Membership).filter_by(business_id=business.id, status="active").all()
    user_ids = [m.user_id for m in memberships]
    users_map = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}

    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.tx_date >= start,
            BusinessTransaction.tx_date <= today,
        )
        .all()
    )
    recons = (
        db.query(Reconciliation)
        .filter(
            Reconciliation.business_id == business.id,
            Reconciliation.reconciliation_date >= start,
            Reconciliation.status == "completed",
        )
        .all()
    )

    stats: dict[str, dict] = {}
    for m in memberships:
        u = users_map.get(m.user_id)
        stats[m.user_id] = {
            "user_id": m.user_id,
            "full_name": u.full_name if u else "Staff Member",
            "email": u.email if u else "",
            "role": m.role,
            "sales_count": 0,
            "sales_total_minor": 0,
            "cash_collected_minor": 0,
            "mpesa_collected_minor": 0,
            "expenses_recorded_minor": 0,
            "reversals_count": 0,
            "reconciliations_count": 0,
            "net_variance_minor": 0,
        }

    for t in txs:
        uid = t.created_by
        if uid not in stats:
            continue
        row = stats[uid]
        if t.status == "reversed":
            row["reversals_count"] += 1
            continue
        if t.tx_type in ("cash_sale", "credit_sale"):
            row["sales_count"] += 1
            row["sales_total_minor"] += t.amount_minor
        if t.tx_type in ("cash_sale", "customer_payment", "other_income"):
            if t.payment_method == "cash":
                row["cash_collected_minor"] += t.amount_minor
            elif t.payment_method == "mpesa":
                row["mpesa_collected_minor"] += t.amount_minor
        elif t.tx_type == "expense":
            row["expenses_recorded_minor"] += t.amount_minor

    for r in recons:
        uid = r.completed_by or r.created_by
        if uid in stats:
            stats[uid]["reconciliations_count"] += 1
            stats[uid]["net_variance_minor"] += r.variance_minor

    members_list = sorted(stats.values(), key=lambda x: (-x["sales_total_minor"], x["full_name"]))
    return {"days": days, "currency": business.currency, "members": members_list}


def get_multi_branch_rollup(db: Session, *, user: User) -> dict:
    """Computes combined executive totals across every shop where the user is owner/manager/accountant — 100% RLS-safe!"""
    mems = (
        db.query(Membership)
        .filter(
            Membership.user_id == user.id,
            Membership.status == "active",
            Membership.role.in_(["owner", "manager", "accountant", "viewer"]),
        )
        .all()
    )
    branches = []
    totals_by_currency: dict[str, dict] = defaultdict(
        lambda: {
            "available_cash_minor": 0,
            "safe_to_spend_minor": 0,
            "net_profit_30d_minor": 0,
            "receivables_minor": 0,
            "payables_minor": 0,
            "shop_count": 0,
        }
    )

    for m in mems:
        biz = db.get(Business, m.business_id)
        if not biz:
            continue
        # Pin strict tenant context per authorized shop one by one (works under NOBYPASSRLS dukapilot_app!)
        set_tenant_context(db, biz.id)
        ov = get_dashboard_overview(db, biz)
        st = get_cached_shop_intelligence_story(db, biz)
        wc = ov["working_capital"]
        perf = ov["performance_overview"]

        branches.append(
            {
                "business_id": biz.id,
                "name": biz.name,
                "location": biz.location,
                "currency": biz.currency,
                "role": m.role,
                "is_demo": biz.is_demo,
                "health_score": st["health"]["score"],
                "health_rating": st["health"]["rating"],
                "available_cash_minor": wc["available_cash_minor"],
                "safe_to_spend_minor": wc["safe_to_spend_on_stock_minor"],
                "net_profit_30d_minor": perf["net_operating_result_minor"],
                "receivables_minor": wc["total_receivables_minor"],
                "payables_minor": wc["total_payables_minor"],
                "today_received_minor": ov["today"]["money_received_minor"],
            }
        )
        agg = totals_by_currency[biz.currency]
        agg["available_cash_minor"] += wc["available_cash_minor"]
        agg["safe_to_spend_minor"] += wc["safe_to_spend_on_stock_minor"]
        agg["net_profit_30d_minor"] += perf["net_operating_result_minor"]
        agg["receivables_minor"] += wc["total_receivables_minor"]
        agg["payables_minor"] += wc["total_payables_minor"]
        agg["shop_count"] += 1

    clear_tenant_context(db)
    return {
        "branch_count": len(branches),
        "totals_by_currency": dict(totals_by_currency),
        "branches": branches,
    }


# ============================================================================
# 7. KENYA TAX READINESS — KRA 3% TURNOVER TAX (TOT) & eTIMS-FRIENDLY CSV
# ============================================================================

def compute_kenya_tax_summary(
    db: Session,
    *,
    business: Business,
    year: int | None = None,
    month: int | None = None,
) -> dict:
    """Computes Kenya KRA Turnover Tax (3% of gross business turnover) summary for a given calendar month."""
    today = datetime.now(timezone.utc).date()
    y = year or today.year
    m = month or today.month
    m_start = date(y, m, 1)
    next_m = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    m_end = next_m - timedelta(days=1)

    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_date >= m_start,
            BusinessTransaction.tx_date <= m_end,
        )
        .order_by(BusinessTransaction.tx_date.asc())
        .all()
    )

    # Gross taxable turnover = confirmed cash_sale + credit_sale + other_income (NEVER owner contributions or debt repayments!)
    cash_sales = sum(t.amount_minor for t in txs if t.tx_type == "cash_sale")
    credit_sales = sum(t.amount_minor for t in txs if t.tx_type == "credit_sale")
    other_income = sum(t.amount_minor for t in txs if t.tx_type == "other_income")
    gross_turnover = cash_sales + credit_sales + other_income

    # Kenya Finance Act Turnover Tax rate = 3% of gross turnover (annualized eligibility KES 1M–25M)
    tot_rate_pct = 3.0
    estimated_tot_minor = int(round(gross_turnover * 0.03))
    annualized_minor = gross_turnover * 12

    # Filing deadline: 20th of the following month
    filing_due = date(next_m.year, next_m.month, 20)
    operating_expenses = sum(t.amount_minor for t in txs if t.tx_type == "expense")
    owner_drawings = sum(t.amount_minor for t in txs if t.tx_type == "owner_withdrawal")
    sales_tx_count = sum(1 for t in txs if t.tx_type in ("cash_sale", "credit_sale", "other_income"))

    if annualized_minor < 100_000_000:  # < KES 1,000,000/yr
        eligibility_note = "Annualized turnover is below the KES 1,000,000 KRA Turnover Tax threshold (informational estimate only)."
    elif annualized_minor <= 2_500_000_000:  # <= KES 25,000,000/yr
        eligibility_note = "Within Kenya KRA Turnover Tax band (KES 1M–25M annual turnover, 3% monthly gross sales due by the 20th of next month)."
    else:
        eligibility_note = "Annualized turnover exceeds KES 25M — consult a CPA regarding standard Income Tax & VAT (16%) registration."

    return {
        "business_name": business.name,
        "kra_pin": business.kra_pin or "Not set (add in Shop Settings)",
        "currency": business.currency,
        "period": {"year": y, "month": m, "start": m_start.isoformat(), "end": m_end.isoformat()},
        "filing_due_date": filing_due.isoformat(),
        "cash_sales_minor": cash_sales,
        "credit_sales_minor": credit_sales,
        "other_income_minor": other_income,
        "gross_taxable_turnover_minor": gross_turnover,
        "sales_transactions_count": sales_tx_count,
        "tot_rate_pct": tot_rate_pct,
        "estimated_tot_minor": estimated_tot_minor,
        "annualized_turnover_minor": annualized_minor,
        "recorded_business_expenses_minor": operating_expenses,
        "excluded_owner_withdrawals_minor": owner_drawings,
        "eligibility_note": eligibility_note,
        "disclaimer": (
            "Prepared directly from your confirmed double-entry ledger (excluding reversed entries, owner capital, "
            "and duplicate credit repayments). Confirm final returns on KRA iTax / eTIMS with your tax advisor."
        ),
    }


def generate_etims_csv(
    db: Session,
    *,
    business: Business,
    year: int | None = None,
    month: int | None = None,
) -> tuple[str, str]:
    """Generates a clean KRA eTIMS-friendly sales register CSV for the requested month."""
    today = datetime.now(timezone.utc).date()
    y = year or today.year
    m = month or today.month
    m_start = date(y, m, 1)
    next_m = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    m_end = next_m - timedelta(days=1)

    txs = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.status == "confirmed",
            BusinessTransaction.tx_type.in_(["cash_sale", "credit_sale", "other_income"]),
            BusinessTransaction.tx_date >= m_start,
            BusinessTransaction.tx_date <= m_end,
        )
        .order_by(BusinessTransaction.tx_date.asc(), BusinessTransaction.created_at.asc())
        .all()
    )

    cust_ids = list({t.customer_id for t in txs if t.customer_id})
    cust_map = {c.id: c.name for c in db.query(Customer).filter(Customer.business_id == business.id, Customer.id.in_(cust_ids)).all()} if cust_ids else {}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Seller KRA PIN",
        "Shop Name",
        "Invoice/Receipt Ref",
        "Transaction Date",
        "Sale Type",
        "Buyer Name",
        "Payment Mode",
        "M-Pesa Code",
        "Currency",
        "Gross Amount",
        "Est. TOT (3%)",
        "Description",
    ])
    for t in txs:
        gross = t.amount_minor / 100
        tot = round(gross * 0.03, 2)
        writer.writerow([
            business.kra_pin or "",
            business.name,
            t.reference,
            t.tx_date.isoformat(),
            t.tx_type,
            cust_map.get(t.customer_id, "Walk-in Customer"),
            t.payment_method.upper(),
            t.mpesa_reference or "",
            t.currency,
            f"{gross:.2f}",
            f"{tot:.2f}",
            t.description,
        ])

    filename = f"dukapilot_kra_etims_{y}_{m:02d}.csv"
    return filename, buf.getvalue()
