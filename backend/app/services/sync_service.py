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

        try:
            if op.operation_type == "transaction":
                tx_data = dict(op.payload)
                tx_data["source"] = "offline_sync"
                tx_data["client_operation_id"] = op_id
                tx_in = TransactionIn(**tx_data)
                tx = record_business_transaction(
                    db,
                    business=business,
                    user_id=user_id,
                    user_role=user_role,
                    payload=tx_in,
                    commit=False,
                )
                sync_rec = SyncOperation(
                    business_id=business.id,
                    user_id=user_id,
                    client_operation_id=op_id,
                    operation_type=op.operation_type,
                    payload_json=json.dumps(op.payload, default=str),
                    status="confirmed",
                    result_resource_id=tx.id,
                    processed_at=datetime.now(timezone.utc),
                )
                db.add(sync_rec)
                db.commit()
                confirmed_count += 1
                results.append({
                    "client_operation_id": op_id,
                    "status": "confirmed",
                    "duplicate": False,
                    "resource_id": tx.id,
                    "message": "Synced and posted to ledger.",
                })
            else:
                raise HTTPException(status_code=422, detail=f"Unsupported sync operation: {op.operation_type}")
        except HTTPException as exc:
            db.rollback()
            is_conflict = exc.status_code in (409, 422)
            st = "conflict" if is_conflict else "rejected"
            if is_conflict:
                conflict_count += 1
            else:
                rejected_count += 1
            # Record failed attempt for visibility unless permission error
            if exc.status_code != 403:
                db.add(
                    SyncOperation(
                        business_id=business.id,
                        user_id=user_id,
                        client_operation_id=op_id,
                        operation_type=op.operation_type,
                        payload_json=json.dumps(op.payload, default=str),
                        status=st,
                        error_message=str(exc.detail),
                        processed_at=datetime.now(timezone.utc),
                    )
                )
                db.commit()
            results.append({
                "client_operation_id": op_id,
                "status": st,
                "duplicate": False,
                "resource_id": None,
                "message": str(exc.detail),
            })
        except Exception as exc:
            db.rollback()
            rejected_count += 1
            results.append({
                "client_operation_id": op_id,
                "status": "rejected",
                "duplicate": False,
                "resource_id": None,
                "message": f"Invalid offline record: {exc}",
            })

    return {
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "confirmed_count": confirmed_count,
        "duplicate_count": duplicate_count,
        "conflict_count": conflict_count,
        "rejected_count": rejected_count,
        "results": results,
    }
