from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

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


