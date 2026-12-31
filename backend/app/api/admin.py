from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db, get_system_session
from app.core.permissions import require_platform_admin
from app.core.security import current_user
from app.models.entities import User
from app.schemas.contracts import AdminInvoiceConfirmIn
from app.services.admin_service import get_platform_admin_overview
from app.services.billing_service import confirm_invoice_payment_by_admin

router = APIRouter()


@router.get("/admin/overview")
def admin_overview(db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_platform_admin(user)
    with get_system_session(db) as sys_db:
        return get_platform_admin_overview(sys_db)


@router.post("/admin/billing/invoices/{invoice_id}/confirm")
def admin_confirm_billing_invoice(
    invoice_id: str,
    payload: AdminInvoiceConfirmIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_platform_admin(user)
    with get_system_session(db) as sys_db:
        return confirm_invoice_payment_by_admin(
            sys_db,
            invoice_id=invoice_id,
            admin_user_id=user.id,
            payment_reference=payload.payment_reference,
            amount_minor=payload.amount_minor,
            notes=payload.notes,
        )


@router.patch("/admin/users/{target_user_id}/toggle-active")
def toggle_user_active(target_user_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_platform_admin(user)
    if target_user_id == user.id:
        raise HTTPException(status_code=422, detail="You cannot deactivate your own admin account.")
    target = db.get(User, target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    target.is_active = not target.is_active
    db.commit()
    return {"id": target.id, "is_active": target.is_active}
