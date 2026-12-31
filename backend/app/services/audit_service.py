import json

from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.models.entities import AuditEvent, OutboxEvent


def record_audit(
    db: Session,
    *,
    business_id: str | None,
    actor_user_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    detail: str = "",
    previous_state: dict | None = None,
    resulting_state: dict | None = None,
    ip_address: str = "",
) -> AuditEvent:
    event = AuditEvent(
        business_id=business_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        previous_state_json=json.dumps(previous_state, default=str) if previous_state else "",
        resulting_state_json=json.dumps(resulting_state, default=str) if resulting_state else "",
        detail=detail,
        request_id=request_id_ctx.get(),
        ip_address=ip_address[:64],
    )
    db.add(event)
    return event


def enqueue_outbox(
    db: Session,
    *,
    business_id: str,
    event_type: str,
    payload: dict,
) -> OutboxEvent:
    ev = OutboxEvent(
        business_id=business_id,
        event_type=event_type,
        payload_json=json.dumps(payload, default=str),
        status="pending",
    )
    db.add(ev)
    return ev
