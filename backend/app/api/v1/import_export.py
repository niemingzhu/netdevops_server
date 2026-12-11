from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.import_export import (
    DeviceExportRequest,
    ImportConfirmRequest,
    ImportConfirmResponse,
    ImportPreviewResponse,
    ImportTaskResponse,
)
from app.services.excel_service import ExcelService

router = APIRouter(prefix="/import-export", tags=["Excel Import & Export"])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _content_disposition(filename: str) -> str:
    encoded = quote(filename)
    return f"attachment; filename=\"{encoded}\"; filename*=UTF-8''{encoded}"


@router.get("/template", summary="下载网络设备资产 Excel 导入模板")
def download_template(
    _: User = Depends(require_permissions(PermCode.DEVICE_IMPORT)),
    db: Session = Depends(get_db),
) -> Response:
    content = ExcelService(db).generate_template()
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": _content_disposition("网络设备资产导入模板.xlsx")},
    )


@router.post(
    "/preview",
    response_model=ApiResponse[ImportPreviewResponse],
    summary="Excel 批量导入预检查（不写入设备表）",
)
async def preview_import(
    request: Request,
    file: UploadFile = File(..., description="上传的 .xlsx 文件"),
    operator: User = Depends(require_permissions(PermCode.DEVICE_IMPORT)),
    db: Session = Depends(get_db),
) -> ApiResponse[ImportPreviewResponse]:
    file_bytes = await file.read()
    result = ExcelService(db).preview_import(
        file_name=file.filename or "upload.xlsx",
        file_bytes=file_bytes,
        operator=operator,
        client_ip=get_client_ip(request),
    )
    return ok(result, message="预检查完成")


@router.post(
    "/confirm",
    response_model=ApiResponse[ImportConfirmResponse],
    summary="确认执行 Excel 批量导入（支持 skip/update/reject 策略）",
)
def confirm_import(
    payload: ImportConfirmRequest,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_IMPORT)),
    db: Session = Depends(get_db),
) -> ApiResponse[ImportConfirmResponse]:
    result = ExcelService(db).confirm_import(
        payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(result, message="导入处理完成")


@router.get(
    "/tasks",
    response_model=ApiResponse[PageResult[ImportTaskResponse]],
    summary="分页查询 Excel 导入任务记录",
)
def list_import_tasks(
    status: str | None = Query(default=None, description="任务状态: previewed/completed/failed"),
    operator_name: str | None = Query(default=None, description="导入人姓名"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.DEVICE_IMPORT)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[ImportTaskResponse]]:
    items, total = ExcelService(db).list_tasks(
        status=status,
        operator_name=operator_name,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[ImportTaskResponse.model_validate(t) for t in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.get(
    "/tasks/{task_no}",
    response_model=ApiResponse[ImportTaskResponse],
    summary="查询单条导入任务详情",
)
def get_import_task(
    task_no: str,
    _: User = Depends(require_permissions(PermCode.DEVICE_IMPORT)),
    db: Session = Depends(get_db),
) -> ApiResponse[ImportTaskResponse]:
    task = ExcelService(db).get_task(task_no)
    return ok(ImportTaskResponse.model_validate(task))


@router.get("/tasks/{task_no}/error-report", summary="下载导入任务错误明细报告 (.xlsx)")
def download_error_report(
    task_no: str,
    _: User = Depends(require_permissions(PermCode.DEVICE_IMPORT)),
    db: Session = Depends(get_db),
) -> Response:
    content = ExcelService(db).generate_error_report(task_no)
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": _content_disposition(f"{task_no}_错误明细.xlsx")},
    )


@router.post("/export", summary="按条件流式导出网络设备资产清单 (.xlsx)")
def export_devices(
    request: Request,
    payload: DeviceExportRequest | None = None,
    operator: User = Depends(require_permissions(PermCode.DEVICE_EXPORT)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    filters = payload or DeviceExportRequest()
    stream = ExcelService(db).export_devices_stream(
        filters, operator=operator, client_ip=get_client_ip(request)
    )
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"网络设备资产清单_{ts}.xlsx"
    return StreamingResponse(
        stream,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": _content_disposition(filename)},
    )
