from __future__ import annotations

import logging

from app.db.session import SessionLocal
from app.services.collection_schedule_service import CollectionScheduleService
from app.services.device_collection_service import DeviceCollectionService
from app.tasks.celery_app import celery_app

logger = logging.getLogger("netops.tasks.schedule")


@celery_app.task(name="app.tasks.schedule_tasks.dispatch_due_schedules_task")
def dispatch_due_schedules_task() -> dict[str, object]:
    """Celery Beat 周期心跳任务：扫描数据库定时巡检策略并防重叠派发"""
    with SessionLocal() as db:
        triggered_ids = CollectionScheduleService(db).dispatch_due_schedules()
    if triggered_ids:
        logger.info("定时巡检调度本次派发 %d 个采集任务: %s", len(triggered_ids), triggered_ids)
    return {"triggered_job_ids": triggered_ids}


@celery_app.task(name="app.tasks.schedule_tasks.cleanup_expired_metrics_task")
def cleanup_expired_metrics_task() -> dict[str, int]:
    """定期清理超过保留周期的 device_metrics 历史性能数据，防止表无限增长"""
    with SessionLocal() as db:
        deleted = DeviceCollectionService(db).cleanup_expired_metrics()
    if deleted > 0:
        logger.info("已清理过期设备性能历史记录 %d 条", deleted)
    return {"deleted_metrics": deleted}
