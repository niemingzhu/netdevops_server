from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.models.audit import OperationLog
from app.repositories.log_repo import LogRepository

SENSITIVE_KEYS = {
    "password",
    "old_password",
    "new_password",
    "password_hash",
    "password_encrypted",
    "enable_secret",
    "secret",
    "ssh_private_key",
    "snmp_community",
    "access_token",
    "refresh_token",
    "token",
}


def sanitize_payload(data: Any) -> Any:
    """递归脱敏请求参数中的密码、密钥和 Token 字段"""
    if isinstance(data, dict):
        result: dict[str, Any] = {}
        for k, v in data.items():
            if any(s in str(k).lower() for s in SENSITIVE_KEYS):
                result[k] = "******"
            else:
                result[k] = sanitize_payload(v)
        return result
    if isinstance(data, list):
        return [sanitize_payload(item) for item in data]
    return data


class AuditService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = LogRepository(db)

    def record(
        self,
        *,
        module: str,
        action: str,
        http_method: str,
        request_path: str,
        user_id: int | None = None,
        username: str | None = None,
        client_ip: str | None = None,
        request_params: dict[str, Any] | None = None,
        status_code: int = 200,
        is_success: bool = True,
        error_message: str | None = None,
        duration_ms: int = 0,
    ) -> OperationLog:
        log = OperationLog(
            request_id=request_id_ctx.get(),
            user_id=user_id,
            username=username,
            module=module,
            action=action,
            http_method=http_method,
            request_path=request_path,
            client_ip=client_ip,
            request_params=sanitize_payload(request_params) if request_params else None,
            status_code=status_code,
            is_success=is_success,
            error_message=error_message,
            duration_ms=duration_ms,
        )
        return self.repo.create_operation_log(log)
