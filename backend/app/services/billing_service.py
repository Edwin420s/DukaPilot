import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import (
    resolve_billing_invoice_business_id,
    resolve_billing_invoice_business_id_by_id,
    set_tenant_context,
)
from app.models.entities import (
    BillingInvoice,
    Business,
    Membership,
    Notification,
    Product,
    SecurityEvent,
    Subscription,
)
from app.services.audit_service import record_audit
from app.services.mpesa_service import initiate_daraja_stk_push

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


def serialize_invoice(inv: BillingInvoice) -> dict:
    return {
        "id": inv.id,
        "invoice_number": inv.invoice_number,
        "plan_code": inv.plan_code,
        "amount_minor": inv.amount_minor,
        "currency": inv.currency,
        "status": inv.status,
        "payment_method": inv.payment_method,
        "checkout_request_id": inv.checkout_request_id,
        "payment_reference": inv.payment_reference,
        "payer_phone": inv.payer_phone,
        "issued_at": inv.issued_at.isoformat(),
        "expires_at": inv.expires_at.isoformat() if inv.expires_at else None,
        "paid_at": inv.paid_at.isoformat() if inv.paid_at else None,
    }


def _get_or_create_subscription(db: Session, business: Business) -> Subscription:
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
    return sub


def get_billing_overview(db: Session, business: Business) -> dict:
    sub = _get_or_create_subscription(db, business)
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
    pending_invoice = next((inv for inv in invoices if inv.status in ("pending_payment", "awaiting_payment")), None)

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
        "payment_provider": {
            "mpesa_stk_configured": settings.daraja_stk_configured,
            "shortcode": settings.mpesa_shortcode,
        },
        "pending_invoice": serialize_invoice(pending_invoice) if pending_invoice else None,
        "usage": {
            "members_used": member_count,
            "members_limit": plan["max_members"],
            "products_used": product_count,
            "products_limit": plan["max_products"],
        },
        "available_plans": list(PLANS.values()),
        "invoices": [serialize_invoice(inv) for inv in invoices],
    }


def change_subscription_plan(
    db: Session,
    *,
    business: Business,
    user_id: str,
    plan_code: str,
    payment_method: str = "mpesa",
    payer_phone: str = "",
    http_client: httpx.Client | None = None,
) -> dict:
    """Enforces real payment-verified commercial lifecycle:
    - Free plan: activates immediately.
    - Paid plans: creates an UNPAID invoice (pending_payment / awaiting_payment), initiates M-Pesa STK Push
      if Daraja is configured, and does NOT activate the paid subscription until a verified payment callback
      (or platform admin receipt confirmation) confirms exact payment.
    """
    if plan_code not in PLANS:
        raise HTTPException(status_code=422, detail="Unknown subscription plan.")

    plan = PLANS[plan_code]
    now = datetime.now(timezone.utc)
    sub = _get_or_create_subscription(db, business)
    old_plan = sub.plan_code

    # Free plan requires no payment -> activate immediately
    if plan["price_minor_monthly"] == 0:
        sub.plan_code = "free"
        sub.status = "active"
        sub.price_minor_monthly = 0
        sub.currency = plan["currency"]
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=30)
        record_audit(
            db,
            business_id=business.id,
            actor_user_id=user_id,
            action="billing.plan.changed",
            resource_type="subscription",
            resource_id=sub.id,
            previous_state={"plan_code": old_plan},
            resulting_state={"plan_code": "free", "price_minor_monthly": 0},
            detail=f"from={old_plan}; to=free",
        )
        db.commit()
        overview = get_billing_overview(db, business)
        overview["checkout"] = {"payment_required": False, "status": "activated"}
        return overview

    # Cancel any earlier open unpaid invoices so only one checkout is active
    (
        db.query(BillingInvoice)
        .filter(
            BillingInvoice.business_id == business.id,
            BillingInvoice.status.in_(["pending_payment", "awaiting_payment"]),
        )
        .update({"status": "cancelled"}, synchronize_session=False)
    )

    inv_num = f"DP-{now.strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    inv = BillingInvoice(
        business_id=business.id,
        subscription_id=sub.id,
        invoice_number=inv_num,
        plan_code=plan_code,
        amount_minor=plan["price_minor_monthly"],
        currency=plan["currency"],
        status="awaiting_payment",
        payment_method=payment_method,
        payer_phone=(payer_phone or business.phone or "").strip(),
        issued_at=now,
        expires_at=now + timedelta(hours=24),
        paid_at=None,
    )
    db.add(inv)
    db.flush()

    checkout_instructions = (
        f"Invoice {inv_num} created for {plan['name']} ({plan['currency']} {plan['price_minor_monthly'] / 100:,.2f}). "
        f"Your current plan ({PLANS.get(old_plan, PLANS['free'])['name']}) stays active until payment is verified."
    )

    if payment_method == "mpesa" and settings.daraja_stk_configured and inv.payer_phone:
        try:
            stk = initiate_daraja_stk_push(
                phone_number=inv.payer_phone,
                amount_minor=inv.amount_minor,
                account_reference=inv_num,
                transaction_desc=f"DukaPilot {plan['name']} Plan",
                http_client=http_client,
            )
            inv.status = "pending_payment"
            inv.checkout_request_id = stk["checkout_request_id"]
            inv.provider_payload_json = json.dumps(stk["raw_response"], default=str)
            checkout_instructions = stk["customer_message"]
        except HTTPException as exc:
            inv.status = "failed"
            inv.provider_payload_json = json.dumps({"error": exc.detail})
            db.commit()
            raise

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="billing.checkout.initiated",
        resource_type="billing_invoice",
        resource_id=inv.id,
        resulting_state={
            "invoice_number": inv.invoice_number,
            "plan_code": plan_code,
            "amount_minor": inv.amount_minor,
            "status": inv.status,
        },
        detail=f"invoice={inv.invoice_number}; target_plan={plan_code}; status={inv.status}",
    )
    db.commit()
    db.refresh(inv)

    overview = get_billing_overview(db, business)
    overview["checkout"] = {
        "payment_required": True,
        "invoice_id": inv.id,
        "invoice_number": inv.invoice_number,
        "status": inv.status,
        "amount_minor": inv.amount_minor,
        "currency": inv.currency,
        "checkout_request_id": inv.checkout_request_id,
        "instructions": checkout_instructions,
    }
    return overview


def _activate_paid_invoice(
    db: Session,
    *,
    inv: BillingInvoice,
    payment_reference: str,
    actor_user_id: str | None,
    raw_provider_payload: dict,
    source_label: str,
) -> dict:
    plan = PLANS.get(inv.plan_code)
    if not plan:
        raise HTTPException(status_code=422, detail="Invoice references an unknown plan.")
    sub = db.get(Subscription, inv.subscription_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription record not found.")

    now = datetime.now(timezone.utc)
    old_plan = sub.plan_code

    inv.status = "paid"
    inv.paid_at = now
    inv.payment_reference = payment_reference.strip()
    inv.provider_payload_json = json.dumps(raw_provider_payload, default=str)

    sub.plan_code = inv.plan_code
    sub.status = "active"
    sub.price_minor_monthly = plan["price_minor_monthly"]
    sub.currency = plan["currency"]
    sub.current_period_start = now
    sub.current_period_end = now + timedelta(days=30)

    db.add(
        Notification(
            business_id=inv.business_id,
            channel="in_app",
            category="billing",
            title=f"{plan['name']} plan activated",
            body=f"Payment {inv.payment_reference} verified for invoice {inv.invoice_number}. Your {plan['name']} plan is now active.",
            severity="info",
        )
    )
    if actor_user_id:
        record_audit(
            db,
            business_id=inv.business_id,
            actor_user_id=actor_user_id,
            action="billing.plan.activated",
            resource_type="billing_invoice",
            resource_id=inv.id,
            previous_state={"plan_code": old_plan},
            resulting_state={"plan_code": inv.plan_code, "payment_reference": inv.payment_reference, "source": source_label},
            detail=f"invoice={inv.invoice_number}; ref={inv.payment_reference}; source={source_label}",
        )
    db.commit()
    db.refresh(inv)
    return {
        "invoice": serialize_invoice(inv),
        "subscription_plan": sub.plan_code,
        "subscription_status": sub.status,
        "idempotent_duplicate": False,
    }


def process_billing_payment_webhook(db: Session, payload, raw_body: dict) -> dict:
    """Handles signed payment provider webhook callbacks and activates subscriptions ONLY after exact verified payment."""
    inv_num = payload.invoice_number.strip()
    business_id = resolve_billing_invoice_business_id(db, inv_num)
    if not business_id:
        raise HTTPException(status_code=404, detail="Billing invoice not found.")

    set_tenant_context(db, business_id)
    inv = db.query(BillingInvoice).filter_by(business_id=business_id, invoice_number=inv_num).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Billing invoice not found.")

    # Idempotent replay protection
    if inv.status == "paid":
        if inv.payment_reference == payload.payment_reference.strip() and inv.amount_minor == payload.amount_minor:
            sub = db.get(Subscription, inv.subscription_id)
            return {
                "invoice": serialize_invoice(inv),
                "subscription_plan": sub.plan_code if sub else inv.plan_code,
                "subscription_status": sub.status if sub else "active",
                "idempotent_duplicate": True,
            }
        raise HTTPException(status_code=409, detail="Invoice is already settled with a different payment reference.")

    if payload.status in ("failed", "cancelled"):
        inv.status = payload.status
        inv.provider_payload_json = json.dumps(raw_body, default=str)
        db.commit()
        db.refresh(inv)
        sub = db.get(Subscription, inv.subscription_id)
        return {
            "invoice": serialize_invoice(inv),
            "subscription_plan": sub.plan_code if sub else "free",
            "subscription_status": sub.status if sub else "active",
            "idempotent_duplicate": False,
        }

    # Strictly reject underpayment or amount mismatch
    if payload.amount_minor != inv.amount_minor:
        reason = (
            f"Billing payment amount mismatch for {inv.invoice_number}: "
            f"expected {inv.amount_minor}, received {payload.amount_minor}."
        )
        db.add(SecurityEvent(event_type="billing_payment_amount_mismatch", detail=reason))
        db.commit()
        raise HTTPException(status_code=409, detail=reason)

    return _activate_paid_invoice(
        db,
        inv=inv,
        payment_reference=payload.payment_reference,
        actor_user_id=None,
        raw_provider_payload=raw_body,
        source_label="payment_webhook",
    )


def confirm_invoice_payment_by_admin(
    db: Session,
    *,
    invoice_id: str,
    admin_user_id: str,
    payment_reference: str,
    amount_minor: int | None = None,
    notes: str = "",
) -> dict:
    """Allows a platform administrator to confirm verified bank/M-Pesa settlement for an unpaid invoice."""
    business_id = resolve_billing_invoice_business_id_by_id(db, invoice_id)
    if not business_id:
        raise HTTPException(status_code=404, detail="Billing invoice not found.")
    set_tenant_context(db, business_id)

    inv = db.query(BillingInvoice).filter_by(id=invoice_id, business_id=business_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Billing invoice not found.")
    if inv.status == "paid":
        raise HTTPException(status_code=409, detail="Invoice is already marked paid.")
    if amount_minor is not None and amount_minor != inv.amount_minor:
        raise HTTPException(
            status_code=409,
            detail=f"Amount mismatch: invoice expects {inv.amount_minor}, received {amount_minor}.",
        )
    return _activate_paid_invoice(
        db,
        inv=inv,
        payment_reference=payment_reference,
        actor_user_id=admin_user_id,
        raw_provider_payload={"confirmed_by_admin": admin_user_id, "notes": notes},
        source_label="admin_verified_settlement",
    )


def cancel_pending_invoice(db: Session, *, business: Business, user_id: str, invoice_id: str) -> dict:
    inv = db.query(BillingInvoice).filter_by(id=invoice_id, business_id=business.id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Billing invoice not found.")
    if inv.status not in ("pending_payment", "awaiting_payment"):
        raise HTTPException(status_code=422, detail="Only unpaid pending invoices can be cancelled.")
    inv.status = "cancelled"
    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="billing.invoice.cancelled",
        resource_type="billing_invoice",
        resource_id=inv.id,
        detail=f"invoice={inv.invoice_number}",
    )
    db.commit()
    return get_billing_overview(db, business)


def activate_demo_subscription(db: Session, *, business: Business, user_id: str, plan_code: str = "growth") -> dict:
    """Internal helper strictly restricted to clearly labelled demo shops (is_demo=True)."""
    if not business.is_demo:
        raise HTTPException(status_code=403, detail="Demo subscription activation is restricted to demo shops.")
    plan = PLANS[plan_code]
    now = datetime.now(timezone.utc)
    sub = _get_or_create_subscription(db, business)
    sub.plan_code = plan_code
    sub.status = "active"
    sub.price_minor_monthly = plan["price_minor_monthly"]
    sub.currency = plan["currency"]
    sub.current_period_start = now
    sub.current_period_end = now + timedelta(days=30)
    db.commit()
    return get_billing_overview(db, business)
