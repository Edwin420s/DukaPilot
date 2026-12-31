from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user
from app.models.entities import Business, Supplier, User
from app.schemas.contracts import ReminderIn, SupplierIn, SupplierInvoiceIn, SupplierPaymentIn
from app.services.audit_service import record_audit
from app.services.notification_service import send_supplier_payment_reminder
from app.services.supplier_service import (
    compute_supplier_summary,
    get_supplier_price_comparisons,
    get_supplier_statement,
    list_suppliers_with_balances,
)
from app.services.transaction_service import record_business_transaction, serialize_transaction

router = APIRouter()


@router.post("/businesses/{business_id}/suppliers", status_code=201)
def create_supplier(
    business_id: str,
    payload: SupplierIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "suppliers.manage")
    s = Supplier(
        business_id=business_id,
        name=payload.name.strip(),
        phone=payload.phone.strip(),
        email=payload.email.strip(),
        category=payload.category.strip(),
        notes=payload.notes.strip(),
    )
    db.add(s)
    db.flush()
    record_audit(db, business_id=business_id, actor_user_id=user.id, action="supplier.created", resource_type="supplier", resource_id=s.id, detail=s.name)
    db.commit()
    db.refresh(s)
    return compute_supplier_summary(db, business_id, s)


@router.get("/businesses/{business_id}/suppliers")
def list_suppliers(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "suppliers.view")
    return list_suppliers_with_balances(db, business_id)


@router.get("/businesses/{business_id}/suppliers/price-comparisons")
def supplier_price_comparisons(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "suppliers.view")
    return get_supplier_price_comparisons(db, business_id)


@router.get("/businesses/{business_id}/suppliers/{supplier_id}/statement")
def supplier_statement(
    business_id: str,
    supplier_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "suppliers.view")
    biz = db.get(Business, business_id)
    return get_supplier_statement(db, biz, supplier_id)


@router.post("/businesses/{business_id}/supplier-invoices", status_code=201)
