from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.database import set_tenant_context
from app.core.security import hash_password
from app.models.entities import (
    AccountingPeriod,
    Business,
    FinancialAccount,
    Membership,
    NotificationPreference,
    Subscription,
    User,
)
from app.services.audit_service import record_audit
from app.services.ledger_service import seed_default_coa_and_categories


def create_business_with_defaults(
    db: Session,
    *,
    owner: User,
    name: str,
    business_type: str = "Minimart / Duka",
    location: str = "Nairobi, Kenya",
    phone: str = "",
    email: str = "",
    country_code: str = "KE",
    currency: str = "KES",
    timezone_str: str = "Africa/Nairobi",
    is_demo: bool = False,
) -> Business:
    business = Business(
        name=name,
        business_type=business_type,
        location=location,
        phone=phone,
        email=email or owner.email,
        country_code=country_code.upper(),
        currency=currency.upper(),
        timezone=timezone_str,
        is_demo=is_demo,
    )
    db.add(business)
    db.flush()
    set_tenant_context(db, business.id)

    db.add(Membership(user_id=owner.id, business_id=business.id, role="owner", status="active"))
    seed_default_coa_and_categories(db, business)

    now = datetime.now(timezone.utc)
    month_start = now.date().replace(day=1)
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    month_end = next_month - timedelta(days=1)
    db.add(
        AccountingPeriod(
            business_id=business.id,
            name=month_start.strftime("%Y-%m"),
            start_date=month_start,
            end_date=month_end,
            status="open",
        )
    )
    db.add(
        Subscription(
            business_id=business.id,
            plan_code="free",
            status="active",
            price_minor_monthly=0,
            currency=business.currency,
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
    )
    db.add(NotificationPreference(business_id=business.id, user_id=owner.id))

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=owner.id,
        action="business.created",
        resource_type="business",
        resource_id=business.id,
        detail=f"name={business.name}; currency={business.currency}",
    )
    db.commit()
    db.refresh(business)
    return business


def create_custom_payment_account(
    db: Session,
    *,
    business: Business,
    user: User,
    name: str,
    account_type: str,
    provider_name: str = "",
    account_ref: str = "",
    opening_balance_minor: int = 0,
) -> FinancialAccount:
    existing = db.query(FinancialAccount).filter_by(business_id=business.id, name=name).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this name already exists.")

    existing_codes = {
        row[0] for row in db.query(FinancialAccount.code).filter_by(business_id=business.id).all()
    }
    code_num = 1030
    while str(code_num) in existing_codes:
        code_num += 5

    is_payment = account_type in ("cash", "mobile_money", "bank", "clearing")
    acc = FinancialAccount(
        business_id=business.id,
        code=str(code_num),
        name=name,
        category="asset",
        normal_balance="debit",
        account_type=account_type,
        is_payment_account=is_payment,
        is_system=False,
        provider_name=provider_name,
        account_ref=account_ref,
        currency=business.currency,
    )
    db.add(acc)
    db.flush()

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user.id,
        action="account.created",
        resource_type="financial_account",
        resource_id=acc.id,
        detail=f"name={acc.name}; type={acc.account_type}",
    )
    db.commit()
    db.refresh(acc)

    if opening_balance_minor > 0:
        from app.services.ledger_service import post_opening_balances

        post_opening_balances(
            db,
            business=business,
            user_id=user.id,
            balances=[{"account_id": acc.id, "amount_minor": opening_balance_minor}],
        )
        db.refresh(acc)

    return acc


def invite_team_member(
    db: Session,
    *,
    business: Business,
    actor: User,
    email: str,
    full_name: str,
    role: str,
    temporary_password: str | None = None,
) -> dict:
    clean_email = email.lower().strip()
    target_user = db.query(User).filter_by(email=clean_email).first()
    created_new = False
    temp_pwd_used = None
    if not target_user:
        temp_pwd_used = temporary_password or "DukaStaff2027!"
        target_user = User(
            email=clean_email,
            full_name=full_name.strip() or clean_email.split("@")[0].title(),
            password_hash=hash_password(temp_pwd_used),
            is_email_verified=True,
        )
        db.add(target_user)
        db.flush()
        created_new = True

    existing = (
        db.query(Membership)
        .filter_by(user_id=target_user.id, business_id=business.id)
        .first()
    )
    if existing:
        existing.role = role
        existing.status = "active"
        membership = existing
    else:
        membership = Membership(
            user_id=target_user.id,
            business_id=business.id,
            role=role,
            status="active",
            invited_by=actor.id,
        )
        db.add(membership)
        db.flush()

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=actor.id,
        action="team.member.invited",
        resource_type="membership",
        resource_id=membership.id,
        detail=f"email={clean_email}; role={role}",
    )
    db.commit()
    return {
        "membership_id": membership.id,
        "user_id": target_user.id,
        "email": target_user.email,
        "full_name": target_user.full_name,
        "role": membership.role,
        "status": membership.status,
        "created_account": created_new,
        "temporary_password": temp_pwd_used if created_new else None,
    }
