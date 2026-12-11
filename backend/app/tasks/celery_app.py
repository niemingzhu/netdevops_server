from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "netops_device_collection",
    broker=settings.effective_celery_broker,
    backend=settings.effective_celery_backend,
    include=[
        "app.tasks.device_collection_tasks",
        "app.tasks.schedule_tasks",
    ],
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=settings.COLLECTION_TASK_SOFT_TIME_LIMIT,
    task_time_limit=settings.COLLECTION_TASK_TIME_LIMIT,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    task_eager_propagates=False,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "dispatch-due-collection-schedules": {
            "task": "app.tasks.schedule_tasks.dispatch_due_schedules_task",
            "schedule": 30.0,
        },
        "cleanup-expired-device-metrics": {
            "task": "app.tasks.schedule_tasks.cleanup_expired_metrics_task",
            "schedule": crontab(hour=3, minute=30),
        },
    },
)
