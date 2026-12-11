from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.system import DepartmentCreate, DepartmentResponse, DepartmentUpdate
from app.services.system_service import SystemService

router = APIRouter(prefix="/departments", tags=["Departments"])


@router.get(
    "", response_model=ApiResponse[PageResult[DepartmentResponse]], summary="分页查询部门列表"
)
def list_departments(
    keyword: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[DepartmentResponse]]:
    items, total = SystemService(db).list_departments(
        keyword=keyword,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[DepartmentResponse.model_validate(d) for d in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.post("", response_model=ApiResponse[DepartmentResponse], summary="新增部门")
def create_department(
    payload: DepartmentCreate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[DepartmentResponse]:
    dept = SystemService(db).create_department(
        payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(DepartmentResponse.model_validate(dept), message="部门创建成功")


@router.put("/{dept_id}", response_model=ApiResponse[DepartmentResponse], summary="更新部门")
def update_department(
    dept_id: int,
    payload: DepartmentUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[DepartmentResponse]:
    dept = SystemService(db).update_department(
        dept_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(DepartmentResponse.model_validate(dept), message="部门更新成功")


@router.delete("/{dept_id}", response_model=ApiResponse[None], summary="删除部门")
def delete_department(
    dept_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    SystemService(db).delete_department(
        dept_id, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(None, message="部门已删除")
