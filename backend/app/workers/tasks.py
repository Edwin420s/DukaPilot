from app.core.database import SessionLocal, set_tenant_context, system_rls_bypass
from app.core.logging import logger
from app.models.entities import Business
from app.services.intelligence_service import refresh_and_list_recommendations
from app.services.outbox_service import process_pending_outbox
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.process_outbox_events")
def process_outbox_events() -> dict:
    """Dispatches pending transactional outbox events via real delivery handlers with retries & dead-lettering."""
    db = SessionLocal()
    try:
        return process_pending_outbox(db)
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
        with system_rls_bypass(db):
            businesses = db.query(Business).all()
        for biz in businesses:
            set_tenant_context(db, biz.id)
            refresh_and_list_recommendations(db, biz)
            refreshed += 1
        return {"businesses_refreshed": refreshed}
    finally:
        db.close()
