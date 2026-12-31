import json
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.models.entities import (
    Business,
    CreditSale,
    Customer,
    Notification,
    NotificationPreference,
    OutboxEvent,
    Supplier,
)
from app.services.audit_service import record_audit


def get_notification_providers_status() -> dict:
    return {
        "email": {
            "provider": "SMTP" if settings.smtp_host else "Unconfigured (In-App & Outbox Only)",
            "configured": bool(settings.smtp_host),
        },
        "sms": {
            "provider": "Africa's Talking SMS" if settings.sms_api_key else "Unconfigured (In-App & Outbox Only)",
            "configured": bool(settings.sms_api_key),
        },
    }


def deliver_email(
    *,
    to_email: str,
    subject: str,
    body: str,
    smtp_factory=None,
) -> dict:
    """Delivers an email via configured SMTP server. Never falsely claims delivery when SMTP is unconfigured."""
    recipient = (to_email or "").strip()
    if not recipient:
        return {"delivered": False, "delivery_status": "missing_recipient", "provider": "smtp", "detail": "No recipient email address."}
    if not settings.smtp_host:
        return {
            "delivered": False,
            "delivery_status": "unconfigured",
            "provider": "smtp",
            "detail": "SMTP_HOST is not configured; notification saved in-app and queued in outbox.",
        }

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_email
    msg["To"] = recipient
    msg.set_content(body)

    factory = smtp_factory or smtplib.SMTP
    try:
        with factory(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls and hasattr(server, "starttls"):
                server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        return {"delivered": True, "delivery_status": "sent", "provider": "smtp", "detail": "Accepted by SMTP server."}
    except Exception as exc:
        logger.warning("smtp_delivery_failed error=%s", exc)
        return {"delivered": False, "delivery_status": "failed", "provider": "smtp", "detail": str(exc)}


def deliver_sms(
    *,
    to_phone: str,
    message: str,
    http_client: httpx.Client | None = None,
) -> dict:
    """Delivers an SMS via Africa's Talking REST API. Never falsely claims delivery when API key is missing."""
    recipient = (to_phone or "").strip()
    if not recipient:
        return {"delivered": False, "delivery_status": "missing_recipient", "provider": "africastalking", "detail": "No recipient phone number."}
    if not settings.sms_api_key:
        return {
            "delivered": False,
            "delivery_status": "unconfigured",
            "provider": "africastalking",
            "detail": "SMS_API_KEY is not configured; notification saved in-app and queued in outbox.",
        }

    is_sandbox = settings.africastalking_username.lower() == "sandbox"
    url = (
        "https://api.sandbox.africastalking.com/version1/messaging"
        if is_sandbox
        else "https://api.africastalking.com/version1/messaging"
    )
    form_data = {
        "username": settings.africastalking_username,
        "to": recipient,
        "message": message,
    }
    if settings.africastalking_sender_id:
        form_data["from"] = settings.africastalking_sender_id

    headers = {
        "apiKey": settings.sms_api_key,
        "Accept": "application/json",
    }

    close_client = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        resp = client.post(url, data=form_data, headers=headers)
        data = resp.json() if resp.content else {}
        if resp.status_code not in (200, 201):
            return {
                "delivered": False,
                "delivery_status": "failed",
                "provider": "africastalking",
                "detail": f"Africa's Talking returned HTTP {resp.status_code}",
            }
        recipients = data.get("SMSMessageData", {}).get("Recipients", [])
        if recipients and str(recipients[0].get("status", "")).lower() not in ("success", "sent"):
            return {
                "delivered": False,
                "delivery_status": "failed",
                "provider": "africastalking",
                "detail": str(recipients[0].get("status", "rejected")),
            }
        msg_id = recipients[0].get("messageId", "") if recipients else ""
        return {
            "delivered": True,
            "delivery_status": "sent",
            "provider": "africastalking",
            "provider_message_id": msg_id,
            "detail": "Dispatched via Africa's Talking SMS.",
        }
    except Exception as exc:
        logger.warning("sms_delivery_failed error=%s", exc)
        return {"delivered": False, "delivery_status": "failed", "provider": "africastalking", "detail": str(exc)}
    finally:
        if close_client:
            client.close()


def send_customer_debt_reminder(
    db: Session,
    *,
    business: Business,
    user_id: str,
    customer: Customer,
    outstanding_minor: int,
    channel: str = "sms",
    custom_message: str | None = None,
    http_client: httpx.Client | None = None,
    smtp_factory=None,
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

    delivery = {"delivered": True, "delivery_status": "in_app_logged", "provider": "in_app", "detail": "Saved to shop notifications."}
    if channel == "sms":
        delivery = deliver_sms(to_phone=customer.phone, message=body, http_client=http_client)
        outbox_status = "processed" if delivery["delivered"] else ("awaiting_provider" if delivery["delivery_status"] == "unconfigured" else "pending")
        db.add(
            OutboxEvent(
                business_id=business.id,
                event_type="notification.sms",
                payload_json=json.dumps({"to_phone": customer.phone, "message": body, "customer_id": customer.id}),
                status=outbox_status,
                attempts=1 if delivery["delivered"] else 0,
                last_error="" if delivery["delivered"] else delivery.get("detail", ""),
                processed_at=now if delivery["delivered"] else None,
            )
        )
    elif channel == "email":
        subject = f"Payment reminder from {business.name}"
        delivery = deliver_email(to_email=customer.email, subject=subject, body=body, smtp_factory=smtp_factory)
        outbox_status = "processed" if delivery["delivered"] else ("awaiting_provider" if delivery["delivery_status"] == "unconfigured" else "pending")
        db.add(
            OutboxEvent(
                business_id=business.id,
                event_type="notification.email",
                payload_json=json.dumps({"to_email": customer.email, "subject": subject, "body": body, "customer_id": customer.id}),
                status=outbox_status,
                attempts=1 if delivery["delivered"] else 0,
                last_error="" if delivery["delivered"] else delivery.get("detail", ""),
                processed_at=now if delivery["delivered"] else None,
            )
        )

    notif = Notification(
        business_id=business.id,
        channel=channel,
        category="customer_reminder",
        title=f"Reminder ({delivery['delivery_status']}): {customer.name}",
        body=body,
        severity="info",
    )
    db.add(notif)
    db.flush()

    logger.info(
        "reminder_processed channel=%s delivery_status=%s customer_id=%s business_id=%s",
        channel,
        delivery["delivery_status"],
        customer.id,
        business.id,
    )

    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="customer.reminder.processed",
        resource_type="customer",
        resource_id=customer.id,
        detail=f"channel={channel}; delivery_status={delivery['delivery_status']}; balance_minor={outstanding_minor}",
    )
    db.commit()
    return {
        "status": delivery["delivery_status"],
        "delivered": delivery["delivered"],
        "provider": delivery["provider"],
        "detail": delivery.get("detail", ""),
        "channel": channel,
        "recipient": customer.phone or customer.email or customer.name,
        "message_preview": body,
        "sent_at": now.isoformat(),
    }


def send_supplier_payment_reminder(
    db: Session,
    *,
    business: Business,
    user_id: str,
    supplier: Supplier,
    payable_minor: int,
    channel: str = "in_app",
    http_client: httpx.Client | None = None,
    smtp_factory=None,
) -> dict:
    amt_str = f"{business.currency} {payable_minor / 100:,.2f}"
    body = f"Payment reminder: {amt_str} due to supplier {supplier.name} ({supplier.phone or 'no phone'})."
    now = datetime.now(timezone.utc)

    delivery = {"delivered": True, "delivery_status": "in_app_logged", "provider": "in_app", "detail": "Saved to shop notifications."}
    if channel == "sms" and business.phone:
        delivery = deliver_sms(to_phone=business.phone, message=body, http_client=http_client)
        db.add(
            OutboxEvent(
                business_id=business.id,
                event_type="notification.sms",
                payload_json=json.dumps({"to_phone": business.phone, "message": body, "supplier_id": supplier.id}),
                status="processed" if delivery["delivered"] else ("awaiting_provider" if delivery["delivery_status"] == "unconfigured" else "pending"),
                attempts=1 if delivery["delivered"] else 0,
                last_error="" if delivery["delivered"] else delivery.get("detail", ""),
                processed_at=now if delivery["delivered"] else None,
            )
        )
    elif channel == "email" and business.email:
        subject = f"Supplier payment due: {supplier.name}"
        delivery = deliver_email(to_email=business.email, subject=subject, body=body, smtp_factory=smtp_factory)
        db.add(
            OutboxEvent(
                business_id=business.id,
                event_type="notification.email",
                payload_json=json.dumps({"to_email": business.email, "subject": subject, "body": body, "supplier_id": supplier.id}),
                status="processed" if delivery["delivered"] else ("awaiting_provider" if delivery["delivery_status"] == "unconfigured" else "pending"),
                attempts=1 if delivery["delivered"] else 0,
                last_error="" if delivery["delivered"] else delivery.get("detail", ""),
                processed_at=now if delivery["delivered"] else None,
            )
        )

    notif = Notification(
        business_id=business.id,
        channel=channel,
        category="supplier_reminder",
        title=f"Supplier payment reminder: {supplier.name}",
        body=body,
        severity="warning",
    )
    db.add(notif)
    record_audit(
        db,
        business_id=business.id,
        actor_user_id=user_id,
        action="supplier.reminder.scheduled",
        resource_type="supplier",
        resource_id=supplier.id,
        detail=f"payable_minor={payable_minor}; channel={channel}; delivery_status={delivery['delivery_status']}",
    )
    db.commit()
    return {
        "status": delivery["delivery_status"],
        "delivered": delivery["delivered"],
        "title": notif.title,
        "body": body,
        "message_preview": body,
    }


def get_or_create_preferences(db: Session, business_id: str, user_id: str) -> NotificationPreference:
    pref = db.query(NotificationPreference).filter_by(business_id=business_id, user_id=user_id).first()
    if not pref:
        pref = NotificationPreference(business_id=business_id, user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref
