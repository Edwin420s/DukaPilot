from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.models.entities import Business, CreditSale, Customer, Notification, NotificationPreference, Supplier
from app.services.audit_service import record_audit


def get_notification_providers_status() -> dict:
    return {
        "email": {
            "provider": "SMTP" if settings.smtp_host else "Local Outbox Log",
            "configured": bool(settings.smtp_host),
        },
        "sms": {
            "provider": settings.sms_provider if settings.sms_api_key else "Local Outbox Log (Kenya SMS Ready)",
            "configured": bool(settings.sms_api_key),
        },
    }


def send_customer_debt_reminder(
    db: Session,
    *,
    business: Business,
    user_id: str,
    customer: Customer,
    outstanding_minor: int,
    channel: str = "sms",
    custom_message: str | None = None,
) -> dict:
    amt_str = f"{business.currency} {outstanding_minor / 100:,.2f}"
    body = (custom_message or "").strip() or (
        f"Hello {customer.name}, friendly reminder from {business.name}: "
        f"your current shop credit balance is {amt_str}. Thank you for your continued support."
    )
    now = datetime.now(timezone.utc)

    # Stamp last_reminder_at on open credit sales
    (
        db.query(CreditSale)
        .filter(
            CreditSale.business_id == business.id,
            CreditSale.customer_id == customer.id,
            CreditSale.status.in_(["unpaid", "partial", "disputed"]),
        )
        .update({"last_reminder_at": now})
    )

    notif = Notification(
        business_id=business.id,
        channel=channel,
        category="customer_reminder",
        title=f"Reminder sent to {customer.name}",
        body=body,
        severity="info",
    )
    db.add(notif)
    db.flush()

    logger.info("reminder_dispatched channel=%s customer_id=%s business_id=%s", channel, customer.id, business.id)

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="customer.reminder.sent",
        resource_type="customer",
        resource_id=customer.id,
        detail=f"channel={channel}; balance_minor={outstanding_minor}",
    )
    db.commit()
    return {
        "status": "dispatched",
        "channel": channel,
        "recipient": customer.phone or customer.email or customer.name,
        "message_preview": body,
        "sent_at": now.isoformat(),
    }


