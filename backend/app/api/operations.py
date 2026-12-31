from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user, verify_webhook_signature
from app.models.entities import AuditEvent, Business, MpesaTransaction, Notification, SyncOperation, User
from app.schemas.contracts import (
    MpesaRecordIn,
    MpesaWebhookIn,
    NotificationPrefPatch,
    SubscriptionChangeIn,
    SyncBatchIn,
)
from app.services.billing_service import change_subscription_plan, get_billing_overview
from app.services.mpesa_service import (
    get_mpesa_adapter_status,
    process_mpesa_provider_webhook,
    record_mpesa_reference,
    serialize_mpesa_tx,
    verify_mpesa_transaction_via_adapter,
)
from app.services.notification_service import get_notification_providers_status, get_or_create_preferences
from app.services.sync_service import process_sync_batch

router = APIRouter()


@router.post("/businesses/{business_id}/sync")
def sync_offline_batch(
    business_id: str,
    payload: SyncBatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    membership = require_permission(db, user, business_id, "sync.execute")
    biz = db.get(Business, business_id)
    return process_sync_batch(
        db,
        business=biz,
        user_id=user.id,
        user_role=membership.role,
        operations=payload.operations,
    )


@router.get("/businesses/{business_id}/sync/history")
def sync_history(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "business.view")
    rows = (
        db.query(SyncOperation)
        .filter_by(business_id=business_id)
        .order_by(SyncOperation.processed_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "client_operation_id": r.client_operation_id,
            "operation_type": r.operation_type,
            "status": r.status,
            "result_resource_id": r.result_resource_id,
            "error_message": r.error_message,
            "processed_at": r.processed_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/businesses/{business_id}/mpesa/status")
def mpesa_status(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "accounts.view")
    return get_mpesa_adapter_status()


@router.get("/businesses/{business_id}/mpesa/transactions")
def list_mpesa_transactions(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "accounts.view")
    rows = (
        db.query(MpesaTransaction)
        .filter_by(business_id=business_id)
        .order_by(MpesaTransaction.transacted_at.desc())
        .limit(100)
        .all()
    )
    return [serialize_mpesa_tx(m) for m in rows]


@router.post("/businesses/{business_id}/mpesa/transactions", status_code=201)
def add_mpesa_transaction(
    business_id: str,
    payload: MpesaRecordIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "mpesa.manage")
    biz = db.get(Business, business_id)
    return record_mpesa_reference(db, business=biz, user_id=user.id, payload=payload)


