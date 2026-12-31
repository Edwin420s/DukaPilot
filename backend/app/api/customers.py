from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user
from app.models.entities import Business, Customer, User
from app.schemas.contracts import (
    CreditDisputeIn,
    CreditSaleIn,
    CustomerIn,
    CustomerPatch,
    CustomerPaymentIn,
    ReminderIn,
)
from app.services.audit_service import record_audit
from app.services.customer_service import (
    compute_customer_summary,
    get_customer_statement,
    list_customers_with_balances,
    update_credit_dispute,
)
from app.services.notification_service import send_customer_debt_reminder
from app.services.transaction_service import record_business_transaction, serialize_transaction

router = APIRouter()


@router.post("/businesses/{business_id}/customers", status_code=201)
def create_customer(
    business_id: str,
    payload: CustomerIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "customers.manage")
    c = Customer(
        business_id=business_id,
        name=payload.name.strip(),
        phone=payload.phone.strip(),
        email=payload.email.strip(),
        credit_limit_minor=payload.credit_limit_minor,
        notes=payload.notes.strip(),
    )
    db.add(c)
    db.flush()
    record_audit(db, business_id=business_id, actor_user_id=user.id, action="customer.created", resource_type="customer", resource_id=c.id, detail=c.name)
    db.commit()
    db.refresh(c)
    return compute_customer_summary(db, business_id, c)


@router.get("/businesses/{business_id}/customers")
def list_customers(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "customers.view")
    return list_customers_with_balances(db, business_id)


@router.patch("/businesses/{business_id}/customers/{customer_id}")
def update_customer(
    business_id: str,
    customer_id: str,
    payload: CustomerPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "customers.manage")
    c = db.query(Customer).filter_by(id=customer_id, business_id=business_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return compute_customer_summary(db, business_id, c)


@router.get("/businesses/{business_id}/customers/{customer_id}/statement")
def customer_statement(
    business_id: str,
    customer_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "customers.view")
    biz = db.get(Business, business_id)
    return get_customer_statement(db, biz, customer_id)


@router.post("/businesses/{business_id}/credit-sales", status_code=201)
def create_credit_sale(
    business_id: str,
    payload: CreditSaleIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)
    tx = record_business_transaction(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        payload=SimpleNamespace(
            tx_type="credit_sale",
            amount_minor=payload.amount_minor,
            tx_date=payload.tx_date,
            payment_method="credit",
            account_id=None,
            counter_account_id=None,
            expense_category_id=None,
            customer_id=payload.customer_id,
            credit_sale_id=None,
            supplier_id=None,
            supplier_invoice_id=None,
            product_id=payload.product_id,
            quantity=payload.quantity,
            unit_cost_minor=None,
            due_date=payload.due_date,
            invoice_number=None,
            mpesa_reference=None,
            verification_status="confirmed",
            description=payload.description,
            reference=payload.reference,
            source="web",
            client_operation_id=None,
        ),
        commit=True,
    )
    return serialize_transaction(db, tx)


@router.patch("/businesses/{business_id}/credit-sales/{credit_sale_id}/dispute")
def dispute_credit_sale(
    business_id: str,
    credit_sale_id: str,
    payload: CreditDisputeIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "customers.manage")
    return update_credit_dispute(
        db,
        business_id=business_id,
        user_id=user.id,
        credit_sale_id=credit_sale_id,
        dispute_note=payload.dispute_note,
        status=payload.status,
    )


@router.post("/businesses/{business_id}/customer-payments", status_code=201)
def create_customer_payment(
    business_id: str,
    payload: CustomerPaymentIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "transactions.create")
    biz = db.get(Business, business_id)
    tx = record_business_transaction(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        payload=SimpleNamespace(
            tx_type="customer_payment",
            amount_minor=payload.amount_minor,
            tx_date=payload.payment_date,
            payment_method=payload.payment_method,
            account_id=payload.account_id,
            counter_account_id=None,
            expense_category_id=None,
            customer_id=payload.customer_id,
            credit_sale_id=payload.credit_sale_id,
            supplier_id=None,
            supplier_invoice_id=None,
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


@router.post("/businesses/{business_id}/customers/{customer_id}/remind")
def remind_customer(
    business_id: str,
    customer_id: str,
    payload: ReminderIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "customers.manage")
    biz = db.get(Business, business_id)
    c = db.query(Customer).filter_by(id=customer_id, business_id=business_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found.")
    summary = compute_customer_summary(db, business_id, c)
    return send_customer_debt_reminder(
        db,
        business=biz,
        user_id=user.id,
        customer=c,
        outstanding_minor=summary["outstanding_balance_minor"],
        channel=payload.channel,
        custom_message=payload.custom_message,
    )
