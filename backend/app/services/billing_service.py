import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import BillingInvoice, Business, Membership, Product, Subscription
from app.services.audit_service import record_audit

PLANS = {
    "free": {
        "code": "free",
        "name": "Free",
        "price_minor_monthly": 0,
        "currency": "KES",
        "tagline": "Essential daily money visibility for solo shopkeepers",
        "max_members": 1,
        "max_products": 50,
        "features": [
            "Daily cash & M-Pesa money summary",
            "Personal withdrawal separation",
            "Up to 50 products",
            "Basic reports & CSV export",
        ],
    },
    "starter": {
        "code": "starter",
        "name": "Starter",
        "price_minor_monthly": 19900,  # KES 199/month
        "currency": "KES",
        "tagline": "Complete cash tracking, shop expenses & customer credit book",
        "max_members": 2,
        "max_products": 300,
        "features": [
            "Everything in Free",
            "Full customer credit & repayment ledger",
            "Supplier payables & invoice tracking",
            "Daily cash reconciliation",
            "Up to 2 staff accounts",
        ],
    },
    "growth": {
        "code": "growth",
        "name": "Growth",
        "price_minor_monthly": 39900,  # KES 399/month
        "currency": "KES",
        "tagline": "Smart working-capital protection, advisor insights & reminders",
        "max_members": 5,
        "max_products": 2000,
        "features": [
            "Everything in Starter",
            "Working-capital safe restock engine",
            "Business Advisor insights & action plans",
            "PDF & Excel financial statements",
            "Customer debt reminders & offline sync",
            "Up to 5 team members with roles",
        ],
    },
    "business": {
        "code": "business",
        "name": "Business",
        "price_minor_monthly": 79900,  # KES 799/month
        "currency": "KES",
        "tagline": "Multi-shop controls, accountant access & full audit governance",
        "max_members": 25,
        "max_products": 10000,
        "features": [
            "Everything in Growth",
            "Unlimited shops under one owner account",
            "Dedicated Accountant & Manager permissions",
            "M-Pesa Daraja verification & CSV bulk imports",
            "Full audit history & priority support",
            "Up to 25 team members",
        ],
    },
}


def get_billing_overview(db: Session, business: Business) -> dict:
    sub = db.query(Subscription).filter_by(business_id=business.id).first()
    if not sub:
        now = datetime.now(timezone.utc)
        sub = Subscription(
            business_id=business.id,
            plan_code="free",
            status="active",
            price_minor_monthly=0,
            currency=business.currency,
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
        db.add(sub)
        db.commit()
        db.refresh(sub)

    plan = PLANS.get(sub.plan_code, PLANS["free"])
    member_count = db.query(Membership).filter_by(business_id=business.id, status="active").count()
    product_count = db.query(Product).filter_by(business_id=business.id, is_active=True).count()
    invoices = (
        db.query(BillingInvoice)
        .filter_by(business_id=business.id)
        .order_by(BillingInvoice.issued_at.desc())
        .limit(24)
        .all()
    )

    return {
        "subscription": {
            "id": sub.id,
            "plan_code": sub.plan_code,
            "plan_name": plan["name"],
            "status": sub.status,
            "price_minor_monthly": sub.price_minor_monthly,
            "currency": sub.currency,
            "current_period_start": sub.current_period_start.isoformat(),
            "current_period_end": sub.current_period_end.isoformat(),
        },
        "usage": {
            "members_used": member_count,
            "members_limit": plan["max_members"],
            "products_used": product_count,
            "products_limit": plan["max_products"],
        },
        "available_plans": list(PLANS.values()),
        "invoices": [
            {
                "id": inv.id,
                "invoice_number": inv.invoice_number,
                "plan_code": inv.plan_code,
                "amount_minor": inv.amount_minor,
                "currency": inv.currency,
                "status": inv.status,
                "payment_method": inv.payment_method,
                "issued_at": inv.issued_at.isoformat(),
                "paid_at": inv.paid_at.isoformat() if inv.paid_at else None,
            }
            for inv in invoices
        ],
    }


def change_subscription_plan(
    db: Session,
    *,
    business: Business,
    user_id: str,
    plan_code: str,
    payment_method: str = "mpesa",
) -> dict:
    if plan_code not in PLANS:
        raise HTTPException(status_code=422, detail="Unknown subscription plan.")

    plan = PLANS[plan_code]
    now = datetime.now(timezone.utc)
    sub = db.query(Subscription).filter_by(business_id=business.id).first()
    old_plan = sub.plan_code if sub else "free"
    if not sub:
        sub = Subscription(business_id=business.id)
        db.add(sub)
        db.flush()

    sub.plan_code = plan_code
    sub.status = "active"
    sub.price_minor_monthly = plan["price_minor_monthly"]
    sub.currency = plan["currency"]
    sub.current_period_start = now
    sub.current_period_end = now + timedelta(days=30)

    if plan["price_minor_monthly"] > 0:
        inv_num = f"DP-{now.strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
        db.add(
            BillingInvoice(
                business_id=business.id,
                subscription_id=sub.id,
                invoice_number=inv_num,
                plan_code=plan_code,
                amount_minor=plan["price_minor_monthly"],
                currency=plan["currency"],
                status="paid",
                payment_method=payment_method,
                issued_at=now,
                paid_at=now,
            )
        )

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="billing.plan.changed",
        resource_type="subscription",
        resource_id=sub.id,
        previous_state={"plan_code": old_plan},
        resulting_state={"plan_code": plan_code, "price_minor_monthly": plan["price_minor_monthly"]},
        detail=f"from={old_plan}; to={plan_code}",
    )
    db.commit()
    return get_billing_overview(db, business)
