from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import (
    Business,
    BusinessTransaction,
    Product,
    StockMovement,
    Supplier,
    SupplierInvoice,
    SupplierPayment,
)


def compute_supplier_summary(db: Session, business_id: str, supplier: Supplier) -> dict:
    today = datetime.now(timezone.utc).date()
    invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.business_id == business_id,
            SupplierInvoice.supplier_id == supplier.id,
            SupplierInvoice.status != "reversed",
        )
        .all()
    )
    total_billed = sum(i.total_minor for i in invoices)
    total_paid = sum(i.paid_minor for i in invoices)
    outstanding = max(total_billed - total_paid, 0)
    overdue = sum(
        max(i.total_minor - i.paid_minor, 0)
        for i in invoices
        if i.status in ("unpaid", "partial") and i.due_date < today
    )
    next_due = min(
        (i.due_date for i in invoices if i.status in ("unpaid", "partial") and i.total_minor > i.paid_minor),
        default=None,
    )
    return {
        "id": supplier.id,
        "name": supplier.name,
        "phone": supplier.phone,
        "email": supplier.email,
        "category": supplier.category,
        "notes": supplier.notes,
        "total_billed_minor": total_billed,
        "total_paid_minor": total_paid,
        "outstanding_payable_minor": outstanding,
        "overdue_payable_minor": overdue,
        "is_overdue": overdue > 0,
        "next_due_date": next_due.isoformat() if next_due else None,
        "invoice_count": len(invoices),
        "created_at": supplier.created_at.isoformat(),
    }


def list_suppliers_with_balances(db: Session, business_id: str) -> list[dict]:
    suppliers = (
        db.query(Supplier)
        .filter(Supplier.business_id == business_id, Supplier.is_active.is_(True))
        .order_by(Supplier.name.asc())
        .all()
    )
    return [compute_supplier_summary(db, business_id, s) for s in suppliers]


