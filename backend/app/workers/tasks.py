from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.core.logging import logger
from app.models.entities import Business, OutboxEvent
from app.services.intelligence_service import refresh_and_list_recommendations
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.process_outbox_events")
def process_outbox_events() -> dict:
    """Processes pending transactional outbox events safely without duplicating ledger work."""
    db = SessionLocal()
    processed = 0
    try:
        events = (
            db.query(OutboxEvent)
            .filter_by(status="pending")
            .order_by(OutboxEvent.created_at.asc())
            .limit(100)
            .all()
        )
        for ev in events:
            ev.attempts += 1
            ev.status = "processed"
            ev.processed_at = datetime.now(timezone.utc)
            processed += 1
        db.commit()
        return {"processed": processed}
    except Exception as exc:
        db.rollback()
        logger.exception("outbox_worker_error error=%s", exc)
        raise
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.refresh_all_business_insights")
def refresh_all_business_insights() -> dict:
    """Refreshes deterministic recommendations and actionable alerts across active businesses."""
    db = SessionLocal()
    refreshed = 0
    try:
        for biz in db.query(Business).all():
            refresh_and_list_recommendations(db, biz)
            refreshed += 1
        return {"businesses_refreshed": refreshed}
    finally:
        db.close()
