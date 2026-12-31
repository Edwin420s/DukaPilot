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


