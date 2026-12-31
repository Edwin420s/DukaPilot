from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    AuditEvent,
    Business,
    BusinessTransaction,
    ContactInquiry,
    Membership,
    ModelRun,
    OutboxEvent,
    SecurityEvent,
    Subscription,
    SyncOperation,
    User,
)
from app.services.mpesa_service import get_mpesa_adapter_status
from app.services.notification_service import get_notification_providers_status


def get_platform_admin_overview(db: Session) -> dict:
    """
    Platform administration overview.
    IMPORTANT PRIVACY RULE: Never exposes raw customer financial balances or ledger lines to platform admins.
    Only operational counts, subscription status, AI usage, integration health, and security/audit telemetry.
    """
    total_users = db.query(func.count(User.id)).scalar() or 0
    active_users = db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar() or 0
    total_orgs = db.query(func.count(Business.id)).scalar() or 0
    total_txs = db.query(func.count(BusinessTransaction.id)).scalar() or 0
    pending_outbox = db.query(func.count(OutboxEvent.id)).filter(OutboxEvent.status == "pending").scalar() or 0
    failed_syncs = db.query(func.count(SyncOperation.id)).filter(SyncOperation.status != "confirmed").scalar() or 0

    plan_counts = dict(
        db.query(Subscription.plan_code, func.count(Subscription.id))
        .group_by(Subscription.plan_code)
        .all()
    )
    mrr_minor = int(
        db.query(func.coalesce(func.sum(Subscription.price_minor_monthly), 0))
        .filter(Subscription.status == "active")
        .scalar()
        or 0
    )

    ai_runs_count = db.query(func.count(ModelRun.id)).scalar() or 0
    ai_tokens_total = int(
        db.query(func.coalesce(func.sum(ModelRun.prompt_tokens + ModelRun.completion_tokens), 0)).scalar() or 0
    )
    ai_blocked = db.query(func.count(ModelRun.id)).filter(ModelRun.status == "blocked").scalar() or 0

    orgs = db.query(Business).order_by(Business.created_at.desc()).limit(50).all()
    org_rows = []
    for org in orgs:
        sub = db.query(Subscription).filter_by(business_id=org.id).first()
        members = db.query(func.count(Membership.id)).filter_by(business_id=org.id).scalar() or 0
        org_rows.append({
            "id": org.id,
            "name": org.name,
            "location": org.location,
            "currency": org.currency,
            "is_demo": org.is_demo,
            "plan_code": sub.plan_code if sub else "free",
            "subscription_status": sub.status if sub else "active",
            "members_count": members,
            "created_at": org.created_at.isoformat(),
        })

