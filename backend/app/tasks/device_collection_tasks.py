from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from app.core.config import settings
from app.db.session import SessionLocal
from app.repositories.collection_job_repo import CollectionJobRepository
from app.services.device_collection_service import DeviceCollectionService
from app.tasks.celery_app import celery_app

logger = logging.getLogger("netops.tasks.device_collection")


def _run_single_item(
    *,
    job_id: int,
    device_id: int,
    collection_method: str,
    timeout_seconds: int,
    retry_times: int,
    operator_name: str,
) -> None:
    """在独立数据库会话与事务中执行单台设备采集，避免长连接占用会话或单台失败影响整批"""
    with SessionLocal() as db:
        svc = DeviceCollectionService(db)
        try:
            svc.collect_device(
                device_id,
                collection_method=collection_method,
                timeout_seconds=timeout_seconds,
                retry_times=retry_times,
                job_id=job_id,
                operator_name=operator_name,
            )
        except Exception as exc:
            logger.exception("采集任务 job_id=%s 设备 device_id=%s 发生未捕获异常: %s", job_id, device_id, exc)
            db.rollback()
            repo = CollectionJobRepository(db)
            item = repo.get_job_item(job_id, device_id)
            if item and item.status in ("pending", "running"):
                item.status = "failed"
                item.error_type = "worker_error"
                item.error_message = f"采集执行异常 ({type(exc).__name__})"
                item.collected_at = datetime.now(timezone.utc)
                repo.recompute_job_progress(job_id)
                db.commit()


@celery_app.task(
    name="app.tasks.device_collection_tasks.execute_collection_job_task",
    bind=True,
    acks_late=True,
    max_retries=0,
)
def execute_collection_job_task(
    self,
    job_id: int,
    max_concurrency: int = 10,
    timeout_seconds: int = 60,
    retry_times: int = 1,
) -> dict[str, object]:
    """
    Celery Worker 执行采集批次任务：
    - 仅接收 job_id 与受控并发/超时参数（绝不传递任何明文凭据）
    - 通过受控线程池并发执行单台设备采集，每台设备使用独立 DB Session 与设备级互斥锁
    """
    with SessionLocal() as db:
        repo = CollectionJobRepository(db)
        job = repo.get_job_by_id(job_id)
        if not job:
            return {"job_id": job_id, "status": "not_found"}
        if job.status == "cancelled":
            return {"job_id": job_id, "status": "cancelled"}

        job.status = "running"
        if not job.started_at:
            job.started_at = datetime.now(timezone.utc)
        operator_name = job.created_by_name or "自动采集"
        items, _ = repo.list_job_items(job_id, status="pending", page=1, page_size=settings.COLLECTION_MAX_BATCH_DEVICES)
        work_items = [(it.device_id, it.collection_method) for it in items]
        db.commit()

    if not work_items:
        with SessionLocal() as db:
            repo = CollectionJobRepository(db)
            updated = repo.recompute_job_progress(job_id)
            db.commit()
            return {"job_id": job_id, "status": updated.status if updated else "unknown"}

    workers = max(1, min(max_concurrency, settings.COLLECTION_MAX_CONCURRENCY, len(work_items)))
    if workers == 1:
        for dev_id, method in work_items:
            _run_single_item(
                job_id=job_id,
                device_id=dev_id,
                collection_method=method,
                timeout_seconds=timeout_seconds,
                retry_times=retry_times,
                operator_name=operator_name,
            )
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(
                    _run_single_item,
                    job_id=job_id,
                    device_id=dev_id,
                    collection_method=method,
                    timeout_seconds=timeout_seconds,
                    retry_times=retry_times,
                    operator_name=operator_name,
                )
                for dev_id, method in work_items
            ]
            for fut in as_completed(futures):
                try:
                    fut.result()
                except Exception as exc:
                    logger.error("批次任务子线程异常 (job_id=%s): %s", job_id, exc)

    with SessionLocal() as db:
        repo = CollectionJobRepository(db)
        final_job = repo.recompute_job_progress(job_id)
        db.commit()
        return {
            "job_id": job_id,
            "status": final_job.status if final_job else "unknown",
            "success_count": final_job.success_count if final_job else 0,
            "failed_count": final_job.failed_count if final_job else 0,
        }
