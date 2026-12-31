from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "dukapilot",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Africa/Nairobi",
    enable_utc=True,
    beat_schedule={
        "process-outbox-every-minute": {
            "task": "app.workers.tasks.process_outbox_events",
            "schedule": 60.0,
        },
        "daily-business-intelligence-refresh": {
            "task": "app.workers.tasks.refresh_all_business_insights",
            "schedule": crontab(hour=19, minute=30),
        },
    },
)
