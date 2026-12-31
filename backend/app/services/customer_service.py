from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import Business, BusinessTransaction, CreditSale, Customer, CustomerPayment
from app.services.audit_service import record_audit


def compute_customer_summary(db: Session, business_id: str, customer: Customer) -> dict:
    today = datetime.now(timezone.utc).date()
    sales = (
        db.query(CreditSale)
        .filter(
            CreditSale.business_id == business_id,
            CreditSale.customer_id == customer.id,
            CreditSale.status != "reversed",
        )
        .all()
    )
    total_credit = sum(s.total_minor for s in sales)
    total_paid = sum(s.paid_minor for s in sales)
    outstanding = max(total_credit - total_paid, 0)
    overdue_minor = sum(
        max(s.total_minor - s.paid_minor, 0)
        for s in sales
        if s.status in ("unpaid", "partial", "disputed") and s.due_date < today
    )
    disputed_count = sum(1 for s in sales if s.status == "disputed")
    next_due = min(
        (s.due_date for s in sales if s.status in ("unpaid", "partial") and s.total_minor > s.paid_minor),
        default=None,
    )

    return {
        "id": customer.id,
        "name": customer.name,
        "phone": customer.phone,
        "email": customer.email,
        "notes": customer.notes,
        "credit_limit_minor": customer.credit_limit_minor,
        "total_credit_minor": total_credit,
        "total_repaid_minor": total_paid,
        "outstanding_balance_minor": outstanding,
        "overdue_balance_minor": overdue_minor,
        "is_overdue": overdue_minor > 0,
        "disputed_count": disputed_count,
        "next_due_date": next_due.isoformat() if next_due else None,
        "credit_sales_count": len(sales),
        "created_at": customer.created_at.isoformat(),
    }


def list_customers_with_balances(db: Session, business_id: str) -> list[dict]:
    customers = (
        db.query(Customer)
        .filter(Customer.business_id == business_id, Customer.is_active.is_(True))
        .order_by(Customer.name.asc())
        .all()
    )
    return [compute_customer_summary(db, business_id, c) for c in customers]


def get_customer_statement(db: Session, business: Business, customer_id: str) -> dict:
    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id, Customer.business_id == business.id)
        .first()
    )
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")

    today = datetime.now(timezone.utc).date()
    summary = compute_customer_summary(db, business.id, customer)
    sales = (
        db.query(CreditSale)
        .filter(CreditSale.business_id == business.id, CreditSale.customer_id == customer.id)
        .order_by(CreditSale.created_at.desc())
        .all()
    )
    payments = (
        db.query(CustomerPayment)
        .filter(CustomerPayment.business_id == business.id, CustomerPayment.customer_id == customer.id)
        .order_by(CustomerPayment.payment_date.desc(), CustomerPayment.created_at.desc())
        .all()
    )

    # Build chronological ledger statement
    events = []
    for s in sales:
        tx = db.get(BusinessTransaction, s.transaction_id)
        if s.status == "reversed":
            continue
        events.append({
            "date": tx.tx_date.isoformat() if tx else s.created_at.date().isoformat(),
            "type": "credit_sale",
            "reference": s.reference,
            "description": tx.description if tx else "Credit sale",
            "charge_minor": s.total_minor,
            "payment_minor": 0,
            "due_date": s.due_date.isoformat(),
            "status": "overdue" if (s.status in ("unpaid", "partial") and s.due_date < today) else s.status,
            "dispute_note": s.dispute_note,
            "credit_sale_id": s.id,
        })
    for p in payments:
        tx = db.get(BusinessTransaction, p.transaction_id)
        if tx and tx.status == "reversed":
            continue
        events.append({
            "date": p.payment_date.isoformat(),
            "type": "repayment",
            "reference": tx.reference if tx else p.id[:8],
            "description": p.notes or f"Payment ({p.payment_method})",
            "charge_minor": 0,
            "payment_minor": p.amount_minor,
            "payment_method": p.payment_method,
            "status": "confirmed",
        })

    events.sort(key=lambda x: x["date"])
    running = 0
    for ev in events:
        running += ev["charge_minor"] - ev["payment_minor"]
        ev["running_balance_minor"] = running

    return {
        "business_name": business.name,
        "currency": business.currency,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "customer": summary,
        "open_credit_sales": [
            {
                "id": s.id,
                "reference": s.reference,
                "total_minor": s.total_minor,
                "paid_minor": s.paid_minor,
                "balance_minor": max(s.total_minor - s.paid_minor, 0),
                "due_date": s.due_date.isoformat(),
                "is_overdue": s.due_date < today and s.total_minor > s.paid_minor,
                "status": s.status,
                "dispute_note": s.dispute_note,
            }
            for s in sales
            if s.status != "reversed"
        ],
        "statement_lines": events,
    }


def update_credit_dispute(
    db: Session,
    *,
    business_id: str,
    user_id: str,
    credit_sale_id: str,
    dispute_note: str,
    status: str,
) -> dict:
    cs = (
        db.query(CreditSale)
        .filter(CreditSale.id == credit_sale_id, CreditSale.business_id == business_id)
        .first()
    )
    if not cs:
        raise HTTPException(status_code=404, detail="Credit sale record not found.")
    cs.dispute_note = dispute_note
    if status == "disputed":
        cs.status = "disputed"
    else:
        cs.status = "paid" if cs.paid_minor >= cs.total_minor else ("partial" if cs.paid_minor > 0 else "unpaid")

    record_audit(
        db,
        business_id=business_id,
        actor_user_id=user_id,
        action="customer.credit.dispute_updated",
        resource_type="credit_sale",
        resource_id=cs.id,
        detail=f"status={cs.status}; note={dispute_note[:120]}",
    )
    db.commit()
    return {
        "id": cs.id,
        "status": cs.status,
        "dispute_note": cs.dispute_note,
    }
