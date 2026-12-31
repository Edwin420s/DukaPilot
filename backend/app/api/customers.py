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
