from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.system import SiteCreate, SiteResponse, SiteUpdate
from app.services.system_service import SystemService

router = APIRouter(prefix="/sites", tags=["Sites"])


@router.get("", response_model=ApiResponse[PageResult[SiteResponse]], summary="分页查询站点列表")
def list_sites(
    keyword: str | None = Query(default=None),
    region: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[SiteResponse]]:
    items, total = SystemService(db).list_sites(
        keyword=keyword,
        region=region,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[SiteResponse.model_validate(s) for s in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.post("", response_model=ApiResponse[SiteResponse], summary="新增站点")
def create_site(
    payload: SiteCreate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[SiteResponse]:
    site = SystemService(db).create_site(payload, operator=operator, client_ip=get_client_ip(request))
    return ok(SiteResponse.model_validate(site), message="站点创建成功")


@router.put("/{site_id}", response_model=ApiResponse[SiteResponse], summary="更新站点")
def update_site(
    site_id: int,
    payload: SiteUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[SiteResponse]:
    site = SystemService(db).update_site(
        site_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(SiteResponse.model_validate(site), message="站点更新成功")


@router.delete("/{site_id}", response_model=ApiResponse[None], summary="删除站点")
def delete_site(
    site_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    SystemService(db).delete_site(site_id, operator=operator, client_ip=get_client_ip(request))
    return ok(None, message="站点已删除")
