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
from app.services.ml_forecasting_service import invalidate_story_cache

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
        "weekly_sales_goal_minor": b.weekly_sales_goal_minor,
        "weekly_profit_goal_minor": b.weekly_profit_goal_minor,
        "kra_pin": b.kra_pin,
        "benchmark_opt_in": b.benchmark_opt_in,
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
    invalidate_story_cache(biz.id)
    return _serialize_business(biz, membership.role)


@router.post("/businesses/{business_id}/opening-balances", status_code=201)
def set_opening_balances(
    business_id: str,
    payload: OpeningBalancesIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "accounts.manage")
    biz = db.get(Business, business_id)
    entry = post_opening_balances(
        db,
        business=biz,
        user_id=user.id,
        balances=[b.model_dump() for b in payload.balances],
        as_of_date=payload.as_of_date,
    )
    return {
        "status": "recorded",
        "journal_entry_id": entry.id if entry else None,
        "opening_balances_configured": biz.opening_balances_configured,
    }


@router.get("/businesses/{business_id}/members")
def list_members(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "business.view")
    rows = (
        db.query(Membership, User)
        .join(User, User.id == Membership.user_id)
        .filter(Membership.business_id == business_id)
        .order_by(Membership.created_at.asc())
        .all()
    )
    return [
        {
            "membership_id": m.id,
            "user_id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": m.role,
            "status": m.status,
            "created_at": m.created_at.isoformat(),
        }
        for m, u in rows
    ]


@router.post("/businesses/{business_id}/members", status_code=201)
def add_member(
    business_id: str,
    payload: MemberInviteIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "team.manage")
    biz = db.get(Business, business_id)
    return invite_team_member(
        db,
        business=biz,
        actor=user,
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        temporary_password=payload.temporary_password,
    )


@router.patch("/members/{membership_id}/role")
def change_member_role(
    membership_id: str,
    payload: MemberRolePatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    target = db.get(Membership, membership_id)
    if not target:
        raise HTTPException(status_code=404, detail="Team membership not found.")
    require_permission(db, user, target.business_id, "team.manage")

    # Prevent leaving business without an active owner
    if target.role == "owner" and payload.role != "owner":
        owners_count = (
            db.query(Membership)
            .filter_by(business_id=target.business_id, role="owner", status="active")
            .count()
        )
        if owners_count <= 1:
            raise HTTPException(status_code=422, detail="Every business must keep at least one Owner.")

    old_role = target.role
    target.role = payload.role
    record_audit(
        db,
        business_id=target.business_id,
        actor_user_id=user.id,
        action="team.member.role_changed",
        resource_type="membership",
        resource_id=target.id,
        previous_state={"role": old_role},
        resulting_state={"role": payload.role},
    )
    db.commit()
    return {"membership_id": target.id, "role": target.role}


@router.delete("/businesses/{business_id}/members/{membership_id}")
def remove_member(
    business_id: str,
    membership_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "team.manage")
    target = db.query(Membership).filter_by(id=membership_id, business_id=business_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Team member not found.")
    if target.role == "owner":
        owners_count = db.query(Membership).filter_by(business_id=business_id, role="owner", status="active").count()
        if owners_count <= 1:
            raise HTTPException(status_code=422, detail="Cannot remove the sole owner of a business.")
    target.status = "suspended"
    record_audit(
        db,
        business_id=business_id,
        actor_user_id=user.id,
        action="team.member.removed",
        resource_type="membership",
        resource_id=target.id,
    )
    db.commit()
    return {"status": "removed", "membership_id": membership_id}


@router.get("/businesses/{business_id}/periods")
def list_periods(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "accounts.view")
    rows = (
        db.query(AccountingPeriod)
        .filter_by(business_id=business_id)
        .order_by(AccountingPeriod.start_date.desc())
        .all()
    )
    return [
        {
            "id": p.id,
            "name": p.name,
            "start_date": p.start_date.isoformat(),
            "end_date": p.end_date.isoformat(),
            "status": p.status,
            "closed_at": p.closed_at.isoformat() if p.closed_at else None,
        }
        for p in rows
    ]


@router.post("/businesses/{business_id}/periods", status_code=201)
def create_period(
    business_id: str,
    payload: AccountingPeriodIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "accounts.manage")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")
    p = AccountingPeriod(
        business_id=business_id,
        name=payload.name.strip(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="open",
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return {
        "id": p.id,
        "name": p.name,
        "start_date": p.start_date.isoformat(),
        "end_date": p.end_date.isoformat(),
        "status": p.status,
    }


@router.post("/businesses/{business_id}/periods/{period_id}/close")
def close_period(business_id: str, period_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "accounts.manage")
    p = db.query(AccountingPeriod).filter_by(id=period_id, business_id=business_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Accounting period not found.")
    p.status = "closed"
    p.closed_by = user.id
    p.closed_at = datetime.now(timezone.utc)
    record_audit(db, business_id=business_id, actor_user_id=user.id, action="period.closed", resource_type="accounting_period", resource_id=p.id)
    db.commit()
    return {"id": p.id, "status": p.status}


@router.post("/businesses/{business_id}/periods/{period_id}/reopen")
def reopen_period(business_id: str, period_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "business.manage")
    p = db.query(AccountingPeriod).filter_by(id=period_id, business_id=business_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Accounting period not found.")
    p.status = "open"
    record_audit(db, business_id=business_id, actor_user_id=user.id, action="period.reopened", resource_type="accounting_period", resource_id=p.id)
    db.commit()
    return {"id": p.id, "status": p.status}
