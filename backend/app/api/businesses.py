from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import ROLE_PERMISSIONS, require_permission
from app.core.security import current_user
from app.models.entities import AccountingPeriod, Business, Membership, User
from app.schemas.contracts import (
    AccountingPeriodIn,
    BusinessIn,
    BusinessPatch,
    MemberInviteIn,
    MemberRolePatch,
    OpeningBalancesIn,
)
from app.services.audit_service import record_audit
from app.services.business_service import create_business_with_defaults, invite_team_member
from app.services.ledger_service import post_opening_balances

router = APIRouter()


def _serialize_business(b: Business, role: str) -> dict:
    return {
        "id": b.id,
        "name": b.name,
        "business_type": b.business_type,
        "location": b.location,
        "phone": b.phone,
        "email": b.email,
        "country_code": b.country_code,
        "currency": b.currency,
        "timezone": b.timezone,
        "allow_negative_stock": b.allow_negative_stock,
        "inventory_valuation_method": b.inventory_valuation_method,
        "awc_receivable_eligibility_pct": b.awc_receivable_eligibility_pct,
        "awc_payable_window_days": b.awc_payable_window_days,
        "awc_protected_reserve_minor": b.awc_protected_reserve_minor,
        "awc_protected_reserve_pct": b.awc_protected_reserve_pct,
        "onboarding_completed": b.onboarding_completed,
        "opening_balances_configured": b.opening_balances_configured,
        "is_demo": b.is_demo,
        "role": role,
        "permissions": sorted(ROLE_PERMISSIONS.get(role, set())),
        "created_at": b.created_at.isoformat(),
    }


@router.post("/businesses", status_code=201)
def create_business(payload: BusinessIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    biz = create_business_with_defaults(
        db,
        owner=user,
        name=payload.name,
        business_type=payload.business_type,
        location=payload.location,
        phone=payload.phone,
        email=payload.email,
        country_code=payload.country_code,
        currency=payload.currency,
        timezone_str=payload.timezone,
    )
    return _serialize_business(biz, "owner")


@router.get("/businesses")
def list_businesses(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = (
        db.query(Business, Membership.role)
        .join(Membership, Membership.business_id == Business.id)
        .filter(Membership.user_id == user.id, Membership.status == "active")
        .order_by(Business.created_at.desc())
        .all()
    )
    return [_serialize_business(b, role) for b, role in rows]


@router.get("/businesses/{business_id}")
def get_business(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    membership = require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return _serialize_business(biz, membership.role)


@router.patch("/businesses/{business_id}")
def update_business(
    business_id: str,
    payload: BusinessPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "business.manage")
    biz = db.get(Business, business_id)
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(biz, k, v)
    record_audit(
        db,
        business_id=biz.id,
        actor_user_id=user.id,
        action="business.updated",
        resource_type="business",
        resource_id=biz.id,
        detail=f"fields={','.join(updates.keys())}",
    )
    db.commit()
    db.refresh(biz)
    return _serialize_business(biz, membership.role)


