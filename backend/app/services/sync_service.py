import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import Business, SyncOperation
from app.schemas.contracts import TransactionIn
from app.services.transaction_service import record_business_transaction


def process_sync_batch(
    db: Session,
    *,
    business: Business,
    user_id: str,
    user_role: str,
    operations: list,
) -> dict:
    """Idempotent offline synchronization endpoint with explicit conflict/rejection reporting."""
    results = []
    confirmed_count = 0
    duplicate_count = 0
    conflict_count = 0
    rejected_count = 0

    for op in operations:
        op_id = op.client_operation_id.strip()
        existing = (
            db.query(SyncOperation)
            .filter_by(business_id=business.id, client_operation_id=op_id)
            .first()
        )
        if existing:
            duplicate_count += 1
            results.append({
                "client_operation_id": op_id,
                "status": "confirmed" if existing.status == "confirmed" else existing.status,
                "duplicate": True,
                "resource_id": existing.result_resource_id,
                "message": "Already synchronized earlier (duplicate safely ignored).",
            })
            continue

