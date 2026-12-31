import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.security import current_user, verify_webhook_signature
from app.models.entities import AuditEvent, Business, MpesaTransaction, Notification, SyncOperation, User
from app.schemas.contracts import (
    BillingWebhookIn,
    MpesaRecordIn,
    MpesaWebhookIn,
    NotificationPrefPatch,
    SubscriptionChangeIn,
    SyncBatchIn,
)
from app.services.billing_service import (
    cancel_pending_invoice,
    change_subscription_plan,
    get_billing_overview,
    process_billing_payment_webhook,
)
from app.services.mpesa_service import (
    get_mpesa_adapter_status,
    process_daraja_native_status_callback,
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


@router.post("/businesses/{business_id}/mpesa/transactions/{mpesa_tx_id}/verify")
def verify_mpesa_transaction(
    business_id: str,
    mpesa_tx_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "mpesa.manage")
    biz = db.get(Business, business_id)
    return verify_mpesa_transaction_via_adapter(db, business=biz, user_id=user.id, mpesa_tx_id=mpesa_tx_id)


def _enforce_mpesa_ip_allowlist(request: Request) -> None:
    allowed = settings.allowed_mpesa_callback_ips
    if not allowed:
        return
    client_ip = (request.headers.get("X-Forwarded-For", "").split(",")[0].strip()) or (
        request.client.host if request.client else ""
    )
    if client_ip not in allowed:
        raise HTTPException(status_code=403, detail="Callback source IP is not in MPESA_ALLOWED_CALLBACK_IPS.")


@router.post("/mpesa/webhook")
async def mpesa_webhook(
    request: Request,
    payload: MpesaWebhookIn,
    x_mpesa_signature: str | None = Header(default=None, alias="X-Mpesa-Signature"),
    x_mpesa_timestamp: str | None = Header(default=None, alias="X-Mpesa-Timestamp"),
    db: Session = Depends(get_db),
):
    """Trusted payment-gateway signed callback with optional IP allowlist & replay timestamp window."""
    _enforce_mpesa_ip_allowlist(request)
    if x_mpesa_timestamp or settings.environment.lower() == "production":
        try:
            ts = int(x_mpesa_timestamp or "0")
        except ValueError:
            raise HTTPException(status_code=401, detail="Invalid X-Mpesa-Timestamp header.")
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if abs(now_ts - ts) > settings.mpesa_webhook_max_age_seconds:
            raise HTTPException(status_code=401, detail="M-Pesa webhook timestamp expired (possible replay).")

    raw_bytes = await request.body()
    if not verify_webhook_signature(raw_bytes, x_mpesa_signature or "", settings.mpesa_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid M-Pesa webhook signature.")
    return process_mpesa_provider_webhook(db, payload, payload.model_dump(mode="json"))


@router.post("/mpesa/daraja/callback")
async def mpesa_daraja_native_callback(
    request: Request,
    token: str | None = Query(default=None),
    x_callback_token: str | None = Header(default=None, alias="X-Callback-Token"),
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
):
    """Direct Safaricom Daraja ResultURL callback authenticated by callback secret header/token, IP allowlist, and ConversationID.

    Prefer passing `Authorization: Bearer <token>` or `X-Callback-Token` via TLS edge/relay where possible;
    query `?token=` is supported for direct Daraja ResultURL delivery and must be scrubbed from reverse-proxy logs.
    """
    _enforce_mpesa_ip_allowlist(request)
    if not settings.mpesa_callback_token:
        raise HTTPException(
            status_code=503,
            detail="MPESA_CALLBACK_TOKEN is not configured; native Daraja callback endpoint is closed.",
        )
    bearer_tok = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer_tok = authorization[7:].strip()
    supplied = (bearer_tok or x_callback_token or token or "").strip()
    if not supplied or not hmac.compare_digest(supplied, settings.mpesa_callback_token):
        raise HTTPException(status_code=401, detail="Invalid Daraja callback authentication token.")
    raw_body = await request.json()
    return process_daraja_native_status_callback(db, raw_body)


@router.get("/businesses/{business_id}/notifications")
def list_notifications(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "business.view")
    rows = (
        db.query(Notification)
        .filter(
            Notification.business_id == business_id,
            (Notification.user_id.is_(None)) | (Notification.user_id == user.id),
        )
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    unread = sum(1 for r in rows if not r.is_read)
    return {
        "unread_count": unread,
        "providers": get_notification_providers_status(),
        "items": [
            {
                "id": r.id,
                "channel": r.channel,
                "category": r.category,
                "title": r.title,
                "body": r.body,
                "severity": r.severity,
                "is_read": r.is_read,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.post("/businesses/{business_id}/notifications/{notif_id}/read")
def mark_notification_read(
    business_id: str,
    notif_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    n = db.query(Notification).filter_by(id=notif_id, business_id=business_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    n.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": n.id, "is_read": True}


@router.post("/businesses/{business_id}/notifications/read-all")
def mark_all_notifications_read(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "business.view")
    now = datetime.now(timezone.utc)
    (
        db.query(Notification)
        .filter(
            Notification.business_id == business_id,
            Notification.is_read.is_(False),
        )
        .update({"is_read": True, "read_at": now})
    )
    db.commit()
    return {"status": "ok"}


@router.get("/businesses/{business_id}/notifications/preferences")
def get_notification_prefs(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "business.view")
    pref = get_or_create_preferences(db, business_id, user.id)
    return {
        "daily_summary_enabled": pref.daily_summary_enabled,
        "low_stock_alerts": pref.low_stock_alerts,
        "overdue_debt_alerts": pref.overdue_debt_alerts,
        "supplier_due_alerts": pref.supplier_due_alerts,
        "email_enabled": pref.email_enabled,
        "sms_enabled": pref.sms_enabled,
    }


@router.patch("/businesses/{business_id}/notifications/preferences")
def update_notification_prefs(
    business_id: str,
    payload: NotificationPrefPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "business.view")
    pref = get_or_create_preferences(db, business_id, user.id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pref, k, v)
    db.commit()
    db.refresh(pref)
    return {
        "daily_summary_enabled": pref.daily_summary_enabled,
        "low_stock_alerts": pref.low_stock_alerts,
        "overdue_debt_alerts": pref.overdue_debt_alerts,
        "supplier_due_alerts": pref.supplier_due_alerts,
        "email_enabled": pref.email_enabled,
        "sms_enabled": pref.sms_enabled,
    }


@router.get("/businesses/{business_id}/billing")
def billing_overview(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "business.view")
    biz = db.get(Business, business_id)
    return get_billing_overview(db, biz)


@router.post("/businesses/{business_id}/billing/plan")
def update_billing_plan(
    business_id: str,
    payload: SubscriptionChangeIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "billing.manage")
    biz = db.get(Business, business_id)
    return change_subscription_plan(
        db,
        business=biz,
        user_id=user.id,
        plan_code=payload.plan_code,
        payment_method=payload.payment_method,
        payer_phone=payload.payer_phone,
    )


@router.post("/businesses/{business_id}/billing/invoices/{invoice_id}/cancel")
def cancel_billing_invoice(
    business_id: str,
    invoice_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_permission(db, user, business_id, "billing.manage")
    biz = db.get(Business, business_id)
    return cancel_pending_invoice(db, business=biz, user_id=user.id, invoice_id=invoice_id)


@router.post("/billing/webhook")
async def billing_payment_webhook(
    request: Request,
    payload: BillingWebhookIn,
    x_billing_signature: str | None = Header(default=None, alias="X-Billing-Signature"),
    db: Session = Depends(get_db),
):
    raw_bytes = await request.body()
    if not verify_webhook_signature(raw_bytes, x_billing_signature or "", settings.billing_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid billing webhook signature.")
    return process_billing_payment_webhook(db, payload, payload.model_dump(mode="json"))


@router.get("/businesses/{business_id}/audit-logs")
def list_audit_logs(business_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    require_permission(db, user, business_id, "audit.view")
    rows = (
        db.query(AuditEvent, User.full_name, User.email)
        .join(User, User.id == AuditEvent.actor_user_id)
        .filter(AuditEvent.business_id == business_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": ev.id,
            "actor_name": fname,
            "actor_email": email,
            "action": ev.action,
            "resource_type": ev.resource_type,
            "resource_id": ev.resource_id,
            "detail": ev.detail,
            "request_id": ev.request_id,
            "created_at": ev.created_at.isoformat(),
        }
        for ev, fname, email in rows
    ]


@router.get("/businesses/{business_id}/export-all")
def export_business_data_portability(
    business_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Kenya DPA 2019 data portability export for the business owner."""
    require_permission(db, user, business_id, "business.manage")
    from app.services.customer_service import list_customers_with_balances
    from app.services.inventory_service import get_inventory_summary
    from app.services.ledger_service import compute_account_balances
    from app.services.supplier_service import list_suppliers_with_balances

    biz = db.get(Business, business_id)
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "business": {"id": biz.id, "name": biz.name, "location": biz.location, "currency": biz.currency},
        "accounts": compute_account_balances(db, business_id),
        "customers": list_customers_with_balances(db, business_id),
        "suppliers": list_suppliers_with_balances(db, business_id),
        "inventory": get_inventory_summary(db, business_id)["products"],
    }
