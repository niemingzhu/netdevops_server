from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.system import DictionaryCreate, DictionaryResponse, DictionaryUpdate
from app.services.system_service import SystemService

router = APIRouter(prefix="/dictionaries", tags=["Dictionaries"])


@router.get(
    "/type/{dict_type}",
    response_model=ApiResponse[list[DictionaryResponse]],
    summary="按字典类型获取启用项（供前端下拉框使用）",
)
def list_active_by_type(
    dict_type: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[DictionaryResponse]]:
    items = SystemService(db).list_active_dicts_by_type(dict_type)
    return ok([DictionaryResponse.model_validate(i) for i in items])


@router.get(
    "",
    response_model=ApiResponse[PageResult[DictionaryResponse]],
    summary="分页查询数据字典",
)
def list_dictionaries(
    dict_type: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[DictionaryResponse]]:
    items, total = SystemService(db).list_dicts(
        dict_type=dict_type,
        keyword=keyword,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[DictionaryResponse.model_validate(i) for i in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.post("", response_model=ApiResponse[DictionaryResponse], summary="新增字典项")
def create_dictionary(
    payload: DictionaryCreate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DICT_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[DictionaryResponse]:
    item = SystemService(db).create_dict(payload, operator=operator, client_ip=get_client_ip(request))
    return ok(DictionaryResponse.model_validate(item), message="字典项创建成功")


@router.put("/{dict_id}", response_model=ApiResponse[DictionaryResponse], summary="更新字典项")
def update_dictionary(
    dict_id: int,
    payload: DictionaryUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DICT_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[DictionaryResponse]:
    item = SystemService(db).update_dict(
        dict_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(DictionaryResponse.model_validate(item), message="字典项更新成功")


@router.delete("/{dict_id}", response_model=ApiResponse[None], summary="删除字典项")
def delete_dictionary(
    dict_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DICT_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    SystemService(db).delete_dict(dict_id, operator=operator, client_ip=get_client_ip(request))
    return ok(None, message="字典项已删除")
