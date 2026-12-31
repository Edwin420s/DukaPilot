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
def create_supplier_invoice(
    business_id: str,
    payload: SupplierInvoiceIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "suppliers.manage")
    biz = db.get(Business, business_id)
    unit_cost = (payload.amount_minor // payload.quantity) if payload.quantity else None
    tx = record_business_transaction(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        payload=SimpleNamespace(
            tx_type="stock_purchase",
            amount_minor=payload.amount_minor,
            tx_date=payload.tx_date,
            payment_method="credit",
            account_id=None,
            counter_account_id=None,
            expense_category_id=None,
            customer_id=None,
            credit_sale_id=None,
            supplier_id=payload.supplier_id,
            supplier_invoice_id=None,
            product_id=payload.product_id,
            quantity=payload.quantity,
            unit_cost_minor=unit_cost,
            due_date=payload.due_date,
            invoice_number=payload.invoice_number,
            mpesa_reference=None,
            verification_status="confirmed",
            description=payload.notes or f"Supplier invoice {payload.invoice_number}",
            reference=payload.invoice_number,
            source="web",
            client_operation_id=None,
        ),
        commit=True,
    )
    return serialize_transaction(db, tx)


@router.post("/businesses/{business_id}/supplier-payments", status_code=201)
def create_supplier_payment(
    business_id: str,
    payload: SupplierPaymentIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "suppliers.manage")
    biz = db.get(Business, business_id)
    tx = record_business_transaction(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        payload=SimpleNamespace(
            tx_type="supplier_payment",
            amount_minor=payload.amount_minor,
            tx_date=payload.payment_date,
            payment_method=payload.payment_method,
            account_id=payload.account_id,
            counter_account_id=None,
            expense_category_id=None,
            customer_id=None,
            credit_sale_id=None,
            supplier_id=payload.supplier_id,
            supplier_invoice_id=payload.supplier_invoice_id,
            product_id=None,
            quantity=None,
            unit_cost_minor=None,
            due_date=None,
            invoice_number=None,
            mpesa_reference=payload.mpesa_reference,
            verification_status=None,
            description=payload.notes,
            reference=None,
            source="web",
            client_operation_id=None,
        ),
        commit=True,
    )
    return serialize_transaction(db, tx)


@router.post("/businesses/{business_id}/suppliers/{supplier_id}/remind")
def remind_supplier_payment(
    business_id: str,
    supplier_id: str,
    payload: ReminderIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "suppliers.manage")
    biz = db.get(Business, business_id)
    s = db.query(Supplier).filter_by(id=supplier_id, business_id=business_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    summary = compute_supplier_summary(db, business_id, s)
    return send_supplier_payment_reminder(
        db,
        business=biz,
        user_id=user.id,
        supplier=s,
        payable_minor=summary["outstanding_payable_minor"],
        channel=payload.channel,
    )
