from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.device_collection import (
    AllCollectionRequest,
    BatchCollectionRequest,
    CollectionJobItemResponse,
    CollectionJobResponse,
    CollectionOverviewResponse,
    DeviceMetricPoint,
    ScheduleCreateRequest,
    ScheduleResponse,
    ScheduleUpdateRequest,
    SingleDeviceCollectionRequest,
)
from app.services.collection_job_service import CollectionJobService
from app.services.collection_schedule_service import CollectionScheduleService
from app.services.device_collection_service import DeviceCollectionService

router = APIRouter(prefix="/device-collection", tags=["Device Auto-Collection"])


@router.get(
    "/overview",
    response_model=ApiResponse[CollectionOverviewResponse],
    summary="获取设备采集运行概览统计",
)
def get_collection_overview(
    _: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[CollectionOverviewResponse]:
    data = DeviceCollectionService(db).get_overview()
    return ok(data)


@router.post(
    "/devices/{device_id}/run",
    response_model=ApiResponse[CollectionJobResponse],
    summary="单台设备立即异步采集",
)
def run_single_device_collection(
    device_id: int,
    request: Request,
    payload: SingleDeviceCollectionRequest | None = Body(default=None),
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_RUN)),
    db: Session = Depends(get_db),
) -> ApiResponse[CollectionJobResponse]:
    req = payload or SingleDeviceCollectionRequest()
    job = CollectionJobService(db).trigger_single(
        device_id, req, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(CollectionJobResponse.model_validate(job), message="已提交单台设备异步采集任务")


@router.post(
    "/batch",
    response_model=ApiResponse[CollectionJobResponse],
    summary="多台设备批量异步采集",
)
def run_batch_device_collection(
    payload: BatchCollectionRequest,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_RUN)),
    db: Session = Depends(get_db),
) -> ApiResponse[CollectionJobResponse]:
    job = CollectionJobService(db).trigger_batch(
        payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(CollectionJobResponse.model_validate(job), message="已提交批量设备异步采集任务")


@router.post(
    "/all/run",
    response_model=ApiResponse[CollectionJobResponse],
    summary="全量（或按条件范围）活跃设备异步采集",
)
def run_all_device_collection(
    request: Request,
    payload: AllCollectionRequest | None = Body(default=None),
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_RUN)),
    db: Session = Depends(get_db),
) -> ApiResponse[CollectionJobResponse]:
    req = payload or AllCollectionRequest()
    job = CollectionJobService(db).trigger_all(
        req, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(CollectionJobResponse.model_validate(job), message="已提交全量设备异步采集任务")


@router.get(
    "/jobs",
    response_model=ApiResponse[PageResult[CollectionJobResponse]],
    summary="分页查询采集批次任务列表",
)
def list_collection_jobs(
    status: str | None = Query(default=None, description="pending/running/success/partial/failed/cancelled"),
    task_type: str | None = Query(default=None, description="single/batch/all/scheduled"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[CollectionJobResponse]]:
    items, total = CollectionJobService(db).list_jobs(
        status=status, task_type=task_type, page=page, page_size=page_size
    )
    return ok(
        PageResult(
            items=[CollectionJobResponse.model_validate(j) for j in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.get(
    "/jobs/{job_id}",
    response_model=ApiResponse[CollectionJobResponse],
    summary="查询单条采集任务状态与进度",
)
def get_collection_job(
    job_id: int,
    _: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[CollectionJobResponse]:
    job = CollectionJobService(db).get_job(job_id)
    return ok(CollectionJobResponse.model_validate(job))


@router.get(
    "/jobs/{job_id}/items",
    response_model=ApiResponse[PageResult[CollectionJobItemResponse]],
    summary="分页查询采集任务下各设备的执行明细与失败原因",
)
def list_collection_job_items(
    job_id: int,
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[CollectionJobItemResponse]]:
    items, total = CollectionJobService(db).list_job_items(
        job_id, status=status, page=page, page_size=page_size
    )
    return ok(
        PageResult(
            items=[CollectionJobItemResponse.model_validate(i) for i in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=ApiResponse[CollectionJobResponse],
    summary="取消等待中或执行中的采集任务",
)
def cancel_collection_job(
    job_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_CANCEL)),
    db: Session = Depends(get_db),
) -> ApiResponse[CollectionJobResponse]:
    job = CollectionJobService(db).cancel_job(
        job_id, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(CollectionJobResponse.model_validate(job), message="采集任务已取消")


@router.get(
    "/devices/{device_id}/history",
    response_model=ApiResponse[PageResult[DeviceMetricPoint]],
    summary="分页查询单台设备的历史运行指标曲线数据",
)
def get_device_collection_history(
    device_id: int,
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    collection_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[DeviceMetricPoint]]:
    items, total = DeviceCollectionService(db).list_device_history(
        device_id,
        start_time=start_time,
        end_time=end_time,
        collection_status=collection_status,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[DeviceMetricPoint.model_validate(m) for m in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


# ==================== 定时巡检策略管理 ====================
@router.get(
    "/schedules",
    response_model=ApiResponse[PageResult[ScheduleResponse]],
    summary="分页查询定时采集策略列表",
)
def list_collection_schedules(
    enabled: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[ScheduleResponse]]:
    items, total = CollectionScheduleService(db).list_schedules(
        enabled=enabled, page=page, page_size=page_size
    )
    return ok(
        PageResult(
            items=[ScheduleResponse.model_validate(s) for s in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.post(
    "/schedules",
    response_model=ApiResponse[ScheduleResponse],
    summary="新增定时采集策略",
)
def create_collection_schedule(
    payload: ScheduleCreateRequest,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    schedule = CollectionScheduleService(db).create_schedule(
        payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(ScheduleResponse.model_validate(schedule), message="定时采集策略创建成功")


@router.get(
    "/schedules/{schedule_id}",
    response_model=ApiResponse[ScheduleResponse],
    summary="查询单条定时采集策略详情",
)
def get_collection_schedule(
    schedule_id: int,
    _: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    schedule = CollectionScheduleService(db).get_schedule(schedule_id)
    return ok(ScheduleResponse.model_validate(schedule))


@router.put(
    "/schedules/{schedule_id}",
    response_model=ApiResponse[ScheduleResponse],
    summary="编辑定时采集策略",
)
def update_collection_schedule(
    schedule_id: int,
    payload: ScheduleUpdateRequest,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    schedule = CollectionScheduleService(db).update_schedule(
        schedule_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(ScheduleResponse.model_validate(schedule), message="定时采集策略更新成功")


@router.delete(
    "/schedules/{schedule_id}",
    response_model=ApiResponse[None],
    summary="删除定时采集策略",
)
def delete_collection_schedule(
    schedule_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    CollectionScheduleService(db).delete_schedule(
        schedule_id, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(None, message="定时采集策略已删除")


@router.post(
    "/schedules/{schedule_id}/enable",
    response_model=ApiResponse[ScheduleResponse],
    summary="启用定时采集策略",
)
def enable_collection_schedule(
    schedule_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    schedule = CollectionScheduleService(db).set_enabled(
        schedule_id, True, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(ScheduleResponse.model_validate(schedule), message="已启用定时采集策略")


@router.post(
    "/schedules/{schedule_id}/disable",
    response_model=ApiResponse[ScheduleResponse],
    summary="停用定时采集策略",
)
def disable_collection_schedule(
    schedule_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    schedule = CollectionScheduleService(db).set_enabled(
        schedule_id, False, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(ScheduleResponse.model_validate(schedule), message="已停用定时采集策略")


@router.post(
    "/schedules/{schedule_id}/run",
    response_model=ApiResponse[CollectionJobResponse],
    summary="立即执行一次指定的定时采集策略",
)
def run_collection_schedule_now(
    schedule_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_COLLECTION_RUN)),
    db: Session = Depends(get_db),
) -> ApiResponse[CollectionJobResponse]:
    job = CollectionScheduleService(db).run_now(
        schedule_id, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(CollectionJobResponse.model_validate(job), message="已立即触发定时巡检任务")
