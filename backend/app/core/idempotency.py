import hashlib
import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import IdempotencyRecord


def compute_request_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_idempotency(
    db: Session,
    business_id: str,
    endpoint: str,
    idempotency_key: str | None,
    payload_dict: dict,
) -> dict | None:
    if not idempotency_key:
        return None
    req_hash = compute_request_hash(payload_dict)
    existing = (
        db.query(IdempotencyRecord)
        .filter(
            IdempotencyRecord.business_id == business_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
            IdempotencyRecord.endpoint == endpoint,
        )
        .first()
    )
    if not existing:
        return None
    if existing.request_hash != req_hash:
        raise HTTPException(
            status_code=409,
            detail="This idempotency key was already used with different request data.",
        )
    return json.loads(existing.response_json)


def store_idempotency(
    db: Session,
    business_id: str,
    endpoint: str,
    idempotency_key: str | None,
    payload_dict: dict,
    response_dict: dict,
    status_code: int = 201,
) -> None:
    if not idempotency_key:
        return
    record = IdempotencyRecord(
        business_id=business_id,
        idempotency_key=idempotency_key,
        endpoint=endpoint,
        request_hash=compute_request_hash(payload_dict),
        status_code=status_code,
        response_json=json.dumps(response_dict, default=str),
    )
    db.add(record)
    db.flush()
