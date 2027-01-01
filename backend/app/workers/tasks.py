from app.core.database import SessionLocal, set_tenant_context
from app.core.logging import logger
from app.models.entities import Business
from app.services.intelligence_service import refresh_and_list_recommendations
from app.services.ml_forecasting_service import trigger_cash_gap_warning_if_needed
from app.services.outbox_service import process_pending_outbox
from app.workers.celery_app import celery_app
from app.workers.system_db import get_worker_system_session


@celery_app.task(name="app.workers.tasks.process_outbox_events")
def process_outbox_events() -> dict:
    """Dispatches pending transactional outbox events via real delivery handlers with retries & dead-lettering."""
    with get_worker_system_session() as sys_db:
        try:
            return process_pending_outbox(sys_db)
        except Exception as exc:
            sys_db.rollback()
            logger.exception("outbox_worker_error error=%s", exc)
            raise


@celery_app.task(name="app.workers.tasks.refresh_all_business_insights")
def refresh_all_business_insights() -> dict:
    """Refreshes deterministic recommendations and actionable alerts across active businesses."""
    refreshed = 0
    with get_worker_system_session() as sys_db:
        biz_ids = [row[0] for row in sys_db.query(Business.id).all()]
    for bid in biz_ids:
        db = SessionLocal()
        try:
            set_tenant_context(db, bid)
            biz = db.get(Business, bid)
            if biz:
                refresh_and_list_recommendations(db, biz)
                trigger_cash_gap_warning_if_needed(db, biz)
                refreshed += 1
        finally:
            db.close()
    return {"businesses_refreshed": refreshed}
