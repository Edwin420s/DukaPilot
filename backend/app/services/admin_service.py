from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import fetch_platform_admin_metrics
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

    pg_metrics = fetch_platform_admin_metrics(db)
    if pg_metrics is not None:
        total_txs = int(pg_metrics.get("total_txs", 0))
        pending_outbox = int(pg_metrics.get("pending_outbox", 0))
        failed_syncs = int(pg_metrics.get("failed_syncs", 0))
        plan_counts = dict(pg_metrics.get("plans_breakdown") or {})
        mrr_minor = int(pg_metrics.get("mrr_minor", 0))
        ai_runs_count = int(pg_metrics.get("ai_runs_count", 0))
        ai_tokens_total = int(pg_metrics.get("ai_tokens_total", 0))
        ai_blocked = int(pg_metrics.get("ai_blocked", 0))
        org_subs = dict(pg_metrics.get("org_subscriptions") or {})
        audit_rows = [
            {
                "id": a.get("id", ""),
                "business_id": a.get("business_id", ""),
                "action": a.get("action", ""),
                "resource_type": a.get("resource_type", ""),
                "detail": "",
                "created_at": str(a.get("created_at", "")),
            }
            for a in (pg_metrics.get("recent_audit_events") or [])
        ]
    else:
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
        org_subs = None
        audit_events = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(30).all()
        audit_rows = [
            {
                "id": a.id,
                "business_id": a.business_id,
                "action": a.action,
                "resource_type": a.resource_type,
                "detail": a.detail,
                "created_at": a.created_at.isoformat(),
            }
            for a in audit_events
        ]

    orgs = db.query(Business).order_by(Business.created_at.desc()).limit(50).all()
    org_rows = []
    for org in orgs:
        if org_subs is not None:
            sub_info = org_subs.get(org.id) or {}
            plan_code = sub_info.get("plan_code", "free")
            sub_status = sub_info.get("status", "active")
        else:
            sub = db.query(Subscription).filter_by(business_id=org.id).first()
            plan_code = sub.plan_code if sub else "free"
            sub_status = sub.status if sub else "active"
        members = db.query(func.count(Membership.id)).filter_by(business_id=org.id).scalar() or 0
        org_rows.append({
            "id": org.id,
            "name": org.name,
            "location": org.location,
            "currency": org.currency,
            "is_demo": org.is_demo,
            "plan_code": plan_code,
            "subscription_status": sub_status,
            "members_count": members,
            "created_at": org.created_at.isoformat(),
        })

    users = db.query(User).order_by(User.created_at.desc()).limit(50).all()
    user_rows = [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "is_active": u.is_active,
            "is_email_verified": u.is_email_verified,
            "mfa_enabled": u.mfa_enabled,
            "is_platform_admin": u.is_platform_admin,
            "created_at": u.created_at.isoformat(),
        }
        for u in users
    ]

    sec_events = db.query(SecurityEvent).order_by(SecurityEvent.created_at.desc()).limit(30).all()
    inquiries = db.query(ContactInquiry).order_by(ContactInquiry.created_at.desc()).limit(20).all()

    return {
        "privacy_notice": "Customer financial records are isolated and not exposed in Platform Administration.",
        "summary": {
            "total_users": total_users,
            "active_users": active_users,
            "total_organizations": total_orgs,
            "total_transactions_recorded": total_txs,
            "mrr_minor": mrr_minor,
            "plans_breakdown": plan_counts,
            "pending_outbox_events": pending_outbox,
            "failed_sync_operations": failed_syncs,
        },
        "ai_monitoring": {
            "provider_mode": "claude_api" if settings.anthropic_api_key else "deterministic_grounded",
            "total_runs": ai_runs_count,
            "total_tokens": ai_tokens_total,
            "blocked_injection_attempts": ai_blocked,
        },
        "integrations": {
            "mpesa": get_mpesa_adapter_status(),
            "notifications": get_notification_providers_status(),
            "database_engine": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
            "environment": settings.environment,
        },
        "organizations": org_rows,
        "users": user_rows,
        "security_events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "ip_address": e.ip_address,
                "detail": e.detail,
                "created_at": e.created_at.isoformat(),
            }
            for e in sec_events
        ],
        "recent_audit_events": audit_rows,
        "contact_inquiries": [
            {
                "id": c.id,
                "name": c.name,
                "email": c.email,
                "shop_name": c.shop_name,
                "message": c.message,
                "created_at": c.created_at.isoformat(),
            }
            for c in inquiries
        ],
    }
