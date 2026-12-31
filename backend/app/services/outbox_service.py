import json
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.core.database import get_system_session, set_tenant_context
from app.core.logging import logger
from app.models.entities import Business, OutboxEvent
from app.services.intelligence_service import refresh_and_list_recommendations
from app.services.mpesa_service import verify_mpesa_transaction_via_adapter
from app.services.notification_service import deliver_email, deliver_sms


def _dispatch_single_event(
    db: Session,
    ev: OutboxEvent,
    *,
    http_client: httpx.Client | None = None,
    smtp_factory=None,
) -> tuple[str, str]:
    """Executes the real side-effect for a queued transactional outbox event.

    Returns (resulting_status, error_detail) where resulting_status is one of:
    'processed' | 'awaiting_provider' | 'retry' | 'dead_letter'.
    """
    try:
        payload = json.loads(ev.payload_json or "{}")
    except json.JSONDecodeError as exc:
        return "dead_letter", f"Malformed outbox payload JSON: {exc}"

    set_tenant_context(db, ev.business_id)

    if ev.event_type == "notification.sms":
        res = deliver_sms(
            to_phone=payload.get("to_phone", ""),
            message=payload.get("message", ""),
            http_client=http_client,
        )
        if res["delivered"]:
            return "processed", ""
        if res["delivery_status"] == "unconfigured":
            return "awaiting_provider", res.get("detail", "SMS provider unconfigured")
        if res["delivery_status"] == "missing_recipient":
            return "dead_letter", res.get("detail", "Missing phone")
        return "retry", res.get("detail", "SMS delivery failed")

    if ev.event_type == "notification.email":
        res = deliver_email(
            to_email=payload.get("to_email", ""),
            subject=payload.get("subject", "DukaPilot Notification"),
            body=payload.get("body", ""),
            smtp_factory=smtp_factory,
        )
        if res["delivered"]:
            return "processed", ""
        if res["delivery_status"] == "unconfigured":
            return "awaiting_provider", res.get("detail", "SMTP unconfigured")
        if res["delivery_status"] == "missing_recipient":
            return "dead_letter", res.get("detail", "Missing email")
        return "retry", res.get("detail", "SMTP delivery failed")

    if ev.event_type == "ledger.journal.posted":
        # Transactional ledger journal event acknowledged cleanly for downstream subscribers/audit
        if not payload.get("entry_id"):
            return "dead_letter", "Missing entry_id in ledger.journal.posted event"
        logger.info(
            "outbox_ledger_event_dispatched business_id=%s entry_id=%s source=%s",
            ev.business_id,
            payload.get("entry_id"),
            payload.get("source_type", ""),
        )
        return "processed", ""

    if ev.event_type == "insights.refresh":
        biz = db.get(Business, ev.business_id)
        if not biz:
            return "dead_letter", "Business no longer exists"
        refresh_and_list_recommendations(db, biz)
        return "processed", ""

    if ev.event_type == "mpesa.status_check":
        biz = db.get(Business, ev.business_id)
        mpesa_tx_id = payload.get("mpesa_tx_id", "")
        user_id = payload.get("user_id", "")
        if not biz or not mpesa_tx_id or not user_id:
            return "dead_letter", "Incomplete mpesa.status_check payload"
        try:
            verify_mpesa_transaction_via_adapter(
                db,
                business=biz,
                user_id=user_id,
                mpesa_tx_id=mpesa_tx_id,
                http_client=http_client,
            )
            return "processed", ""
        except Exception as exc:
            status_code = getattr(exc, "status_code", 500)
            detail = str(getattr(exc, "detail", exc))
            if status_code == 503:
                return "awaiting_provider", detail
            return "retry", detail

    return "dead_letter", f"Unsupported outbox event_type '{ev.event_type}'"


def process_pending_outbox(
    db: Session,
    *,
    limit: int = 100,
    max_attempts: int = 5,
    http_client: httpx.Client | None = None,
    smtp_factory=None,
) -> dict:
    """Dispatches pending outbox events with real delivery handlers, retry limits, and dead-lettering."""
    with get_system_session(db) as sys_db:
        events = (
            sys_db.query(OutboxEvent)
            .filter_by(status="pending")
            .order_by(OutboxEvent.created_at.asc())
            .limit(limit)
            .all()
        )

        counts = {"processed": 0, "retried": 0, "awaiting_provider": 0, "dead_letter": 0}
        now = datetime.now(timezone.utc)

        for ev in events:
            ev.attempts += 1
            try:
                outcome, detail = _dispatch_single_event(
                    sys_db,
                    ev,
                    http_client=http_client,
                    smtp_factory=smtp_factory,
                )
            except Exception as exc:
                logger.exception("outbox_event_dispatch_error event_id=%s error=%s", ev.id, exc)
                outcome, detail = "retry", str(exc)

            if outcome == "processed":
                ev.status = "processed"
                ev.last_error = ""
                ev.processed_at = now
                counts["processed"] += 1
            elif outcome == "awaiting_provider":
                ev.status = "awaiting_provider"
                ev.last_error = detail[:500]
                counts["awaiting_provider"] += 1
            elif outcome == "dead_letter" or ev.attempts >= max_attempts:
                ev.status = "dead_letter"
                ev.last_error = detail[:500]
                counts["dead_letter"] += 1
            else:
                ev.status = "pending"
                ev.last_error = detail[:500]
                counts["retried"] += 1

            sys_db.commit()

        return counts
