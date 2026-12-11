from __future__ import annotations

import logging
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import openpyxl
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exception_handlers import (
    AppException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.core.permissions import PermCode, user_has_permissions
from app.models.audit import AssetChangeLog, ImportTask
from app.models.device import NetworkDevice
from app.models.organization import Dictionary
from app.models.rbac import User
from app.repositories.device_repo import DeviceRepository
from app.repositories.import_task_repo import ImportTaskRepository
from app.schemas.import_export import (
    DeviceExportRequest,
    ImportConfirmRequest,
    ImportConfirmResponse,
    ImportPreviewResponse,
    ImportRowError,
)
from app.services.audit_service import AuditService
from app.services.device_service import TRACKED_DEVICE_FIELDS, _snapshot_device, _to_json_safe
from app.utils.excel_helper import (
    FIELD_TO_HEADER,
    HEADER_TO_FIELD,
    REQUIRED_FIELDS,
    build_device_template_bytes,
    build_error_report_bytes,
    clean_cell_str,
    parse_excel_date,
    parse_excel_port,
    stream_devices_excel,
    validate_ip_str,
)

logger = logging.getLogger("netops.excel")
STAGING_DIR = Path("storage/import_staging")
MAX_ZIP_ENTRIES = 200


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ExcelService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.device_repo = DeviceRepository(db)
        self.task_repo = ImportTaskRepository(db)
        self.audit = AuditService(db)

    def _can_manage_all_tasks(self, operator: User) -> bool:
        return user_has_permissions(operator, (PermCode.IMPORT_MANAGE_ALL,))

    def _assert_task_access(self, task: ImportTask, operator: User) -> None:
        if self._can_manage_all_tasks(operator):
            return
        if task.operator_id != operator.id:
            raise ForbiddenException("无权访问或操作其他用户创建的导入任务")

    def cleanup_expired_tasks(self) -> int:
        """
        清理过期预检任务（默认超过 24 小时）：
        1. 数据库中标记为 expired 并清空 staging_data
        2. 清理历史遗留在本地 storage/import_staging 目录的过期暂存文件
        """
        now = datetime.now(timezone.utc)
        expired_count = self.task_repo.mark_expired_tasks(now=now)
        if expired_count > 0:
            self.db.commit()

        # 顺带清理历史本地遗留的暂存 JSON 文件
        if STAGING_DIR.exists():
            ttl_sec = settings.IMPORT_STAGING_TTL_HOURS * 3600
            now_ts = time.time()
            for file_path in STAGING_DIR.glob("*.json"):
                try:
                    if now_ts - file_path.stat().st_mtime >= ttl_sec:
                        file_path.unlink(missing_ok=True)
                except OSError:
                    continue
        return expired_count

    def _get_dict_options(self) -> dict[str, list[str]]:
        rows = self.db.scalars(
            select(Dictionary)
            .where(Dictionary.is_active.is_(True))
            .order_by(Dictionary.dict_type.asc(), Dictionary.sort_order.asc())
        ).all()
        result: dict[str, list[str]] = {}
        for row in rows:
            result.setdefault(row.dict_type, []).append(row.dict_code)
        return result

    def generate_template(self) -> bytes:
        return build_device_template_bytes(self._get_dict_options())

    def _validate_zip_safety(self, file_bytes: bytes) -> None:
        """校验 .xlsx (ZIP) 结构完整性、路径遍历与解压总大小，防范 ZIP 炸弹"""
        max_uncompressed = settings.EXCEL_MAX_UNCOMPRESSED_MB * 1024 * 1024
        try:
            with zipfile.ZipFile(BytesIO(file_bytes), "r") as zf:
                infos = zf.infolist()
                if not infos:
                    raise AppException("Excel 文件结构为空", code=40043)
                if len(infos) > MAX_ZIP_ENTRIES:
                    raise AppException(
                        f"Excel 内部压缩条目数 ({len(infos)}) 超过安全限制 ({MAX_ZIP_ENTRIES})",
                        code=40043,
                    )
                total_uncompressed = 0
                for info in infos:
                    if info.filename.startswith("/") or ".." in Path(info.filename).parts:
                        raise AppException("检测到非法压缩路径，文件已拒绝", code=40043)
                    total_uncompressed += info.file_size
                    if total_uncompressed > max_uncompressed:
                        raise AppException(
                            f"Excel 解压后大小超过安全限制（最大允许 {settings.EXCEL_MAX_UNCOMPRESSED_MB} MB）",
                            code=40042,
                        )
        except AppException:
            raise
        except zipfile.BadZipFile as exc:
            raise AppException("上传文件不是有效的 .xlsx (ZIP) 格式或文件已损坏", code=40043) from exc

    def _validate_upload_and_parse(
        self, file_name: str, file_bytes: bytes
    ) -> list[tuple[int, dict[str, Any]]]:
        """校验文件后缀、大小、ZIP 安全、工作表数量、表头、最大行数与解析超时，流式读取行数据"""
        start_monotonic = time.monotonic()

        if not file_name or not file_name.lower().endswith(".xlsx"):
            raise AppException("仅支持 .xlsx 格式的 Excel 文件", code=40040)

        max_bytes = settings.EXCEL_MAX_FILE_SIZE_MB * 1024 * 1024
        if len(file_bytes) == 0:
            raise AppException("上传的 Excel 文件为空", code=40041)
        if len(file_bytes) > max_bytes:
            raise AppException(
                f"文件大小超过限制（最大允许 {settings.EXCEL_MAX_FILE_SIZE_MB} MB）",
                code=40042,
                status_code=413,
            )

        self._validate_zip_safety(file_bytes)

        try:
            wb = openpyxl.load_workbook(BytesIO(file_bytes), read_only=True, data_only=True)
        except Exception as exc:
            raise AppException(f"无法解析 Excel 文件，请确认文件未损坏: {exc}", code=40043) from exc

        try:
            if len(wb.sheetnames) > settings.EXCEL_MAX_SHEETS:
                raise AppException(
                    f"Excel 工作表数量 ({len(wb.sheetnames)}) 超过系统限制 ({settings.EXCEL_MAX_SHEETS})",
                    code=40044,
                )

            sheet_names = [s for s in wb.sheetnames if not s.startswith("_") and s != "填表说明"]
            if not sheet_names:
                raise AppException("Excel 文件中未找到有效的数据工作表", code=40044)

            ws = wb[sheet_names[0]]
            row_iter = ws.iter_rows(values_only=True)
            header_row = next(row_iter, None)
            if not header_row:
                raise AppException("Excel 数据工作表中没有任何数据行", code=40046)

            mapped_cols: dict[int, str] = {}
            for col_idx, raw_col in enumerate(header_row):
                if raw_col is None:
                    continue
                col_name = str(raw_col).strip()
                if col_name in HEADER_TO_FIELD:
                    mapped_cols[col_idx] = HEADER_TO_FIELD[col_name]

            present_fields = set(mapped_cols.values())
            missing_required = [f for f in REQUIRED_FIELDS if f not in present_fields]
            if missing_required:
                missing_labels = [FIELD_TO_HEADER.get(f, f) for f in missing_required]
                raise AppException(
                    f"Excel 缺少必填表头列: {', '.join(missing_labels)}",
                    code=40048,
                )

            rows: list[tuple[int, dict[str, Any]]] = []
            max_rows = settings.EXCEL_MAX_IMPORT_ROWS
            max_parse_sec = settings.EXCEL_MAX_PARSE_SECONDS

            for row_num, raw_values in enumerate(row_iter, start=2):
                if (row_num & 0x7F) == 0 and (time.monotonic() - start_monotonic) > max_parse_sec:
                    raise AppException(
                        f"Excel 解析耗时超过系统限制 ({max_parse_sec} 秒)，请拆分文件后重试",
                        code=40045,
                    )

                normalized: dict[str, Any] = {}
                has_any_value = False
                for col_idx, field in mapped_cols.items():
                    val = raw_values[col_idx] if col_idx < len(raw_values) else None
                    if clean_cell_str(val) is not None or isinstance(val, (date, datetime)):
                        has_any_value = True
                    normalized[field] = val

                if has_any_value:
                    if len(rows) >= max_rows:
                        raise AppException(
                            f"单次导入有效数据行数超过系统限制 ({max_rows} 行)",
                            code=40047,
                        )
                    rows.append((row_num, normalized))
        finally:
            wb.close()

        if not rows:
            raise AppException("Excel 工作表中不包含有效的非空数据行", code=40046)

        return rows

    def _validate_rows_against_db(
        self, raw_rows: list[tuple[int, dict[str, Any]]]
    ) -> tuple[list[dict[str, Any]], list[ImportRowError]]:
        """
        逐行校验字段格式、文件内查重与数据库查重。
        """
        active_devices = self.db.execute(
            select(
                NetworkDevice.id,
                NetworkDevice.hostname,
                NetworkDevice.management_ip,
                NetworkDevice.serial_number,
            ).where(NetworkDevice.is_deleted.is_(False))
        ).all()

        db_host_map = {r.hostname: r.id for r in active_devices}
        db_ip_map = {r.management_ip: r.id for r in active_devices}
        db_sn_map = {r.serial_number: r.id for r in active_devices if r.serial_number}

        seen_hosts: dict[str, int] = {}
        seen_ips: dict[str, int] = {}
        seen_sns: dict[str, int] = {}

        parsed_entries: list[dict[str, Any]] = []
        all_errors: list[ImportRowError] = []

        for row_num, raw in raw_rows:
            row_errors: list[ImportRowError] = []

            hostname = clean_cell_str(raw.get("hostname"))
            mgmt_ip_raw = clean_cell_str(raw.get("management_ip"))
            vendor = clean_cell_str(raw.get("vendor"))
            model = clean_cell_str(raw.get("model"))
            device_type = clean_cell_str(raw.get("device_type"))

            req_vals = {
                "hostname": hostname,
                "management_ip": mgmt_ip_raw,
                "vendor": vendor,
                "model": model,
                "device_type": device_type,
            }
            for f_name, f_val in req_vals.items():
                if not f_val:
                    row_errors.append(
                        ImportRowError(
                            row=row_num,
                            hostname=hostname,
                            management_ip=mgmt_ip_raw,
                            field=FIELD_TO_HEADER.get(f_name, f_name),
                            error_type="validation",
                            message=f"必填字段 '{FIELD_TO_HEADER.get(f_name, f_name)}' 不能为空",
                        )
                    )

            mgmt_ip: str | None = None
            if mgmt_ip_raw:
                mgmt_ip, ip_err = validate_ip_str(mgmt_ip_raw)
                if ip_err:
                    row_errors.append(
                        ImportRowError(
                            row=row_num,
                            hostname=hostname,
                            management_ip=mgmt_ip_raw,
                            field="管理IP",
                            error_type="validation",
                            message=ip_err,
                        )
                    )

            port, port_err = parse_excel_port(raw.get("management_port"), default=22)
            if port_err:
                row_errors.append(
                    ImportRowError(
                        row=row_num,
                        hostname=hostname,
                        management_ip=mgmt_ip or mgmt_ip_raw,
                        field="管理端口",
                        error_type="validation",
                        message=port_err,
                    )
                )

            purchase_date, p_date_err = parse_excel_date(raw.get("purchase_date"))
            if p_date_err:
                row_errors.append(
                    ImportRowError(
                        row=row_num,
                        hostname=hostname,
                        management_ip=mgmt_ip or mgmt_ip_raw,
                        field="采购日期",
                        error_type="validation",
                        message=p_date_err,
                    )
                )

            warranty_date, w_date_err = parse_excel_date(raw.get("warranty_expiry_date"))
            if w_date_err:
                row_errors.append(
                    ImportRowError(
                        row=row_num,
                        hostname=hostname,
                        management_ip=mgmt_ip or mgmt_ip_raw,
                        field="保修到期日期",
                        error_type="validation",
                        message=w_date_err,
                    )
                )

            sn = clean_cell_str(raw.get("serial_number"))

            if hostname:
                if hostname in seen_hosts:
                    row_errors.append(
                        ImportRowError(
                            row=row_num,
                            hostname=hostname,
                            management_ip=mgmt_ip or mgmt_ip_raw,
                            field="设备名称",
                            error_type="file_duplicate",
                            message=f"设备名称 '{hostname}' 与 Excel 第 {seen_hosts[hostname]} 行重复",
                        )
                    )
                else:
                    seen_hosts[hostname] = row_num

            if mgmt_ip:
                if mgmt_ip in seen_ips:
                    row_errors.append(
                        ImportRowError(
                            row=row_num,
                            hostname=hostname,
                            management_ip=mgmt_ip,
                            field="管理IP",
                            error_type="file_duplicate",
                            message=f"管理 IP '{mgmt_ip}' 与 Excel 第 {seen_ips[mgmt_ip]} 行重复",
                        )
                    )
                else:
                    seen_ips[mgmt_ip] = row_num

            if sn:
                if sn in seen_sns:
                    row_errors.append(
                        ImportRowError(
                            row=row_num,
                            hostname=hostname,
                            management_ip=mgmt_ip or mgmt_ip_raw,
                            field="设备序列号",
                            error_type="file_duplicate",
                            message=f"设备序列号 '{sn}' 与 Excel 第 {seen_sns[sn]} 行重复",
                        )
                    )
                else:
                    seen_sns[sn] = row_num

            db_conflict_fields: list[str] = []
            db_dup_errors: list[ImportRowError] = []
            if hostname and hostname in db_host_map:
                db_conflict_fields.append("hostname")
                db_dup_errors.append(
                    ImportRowError(
                        row=row_num,
                        hostname=hostname,
                        management_ip=mgmt_ip or mgmt_ip_raw,
                        field="设备名称",
                        error_type="db_duplicate",
                        message=f"设备名称 '{hostname}' 在数据库中已存在",
                    )
                )
            if mgmt_ip and mgmt_ip in db_ip_map:
                db_conflict_fields.append("management_ip")
                db_dup_errors.append(
                    ImportRowError(
                        row=row_num,
                        hostname=hostname,
                        management_ip=mgmt_ip,
                        field="管理IP",
                        error_type="db_duplicate",
                        message=f"管理 IP '{mgmt_ip}' 在数据库中已存在",
                    )
                )
            if sn and sn in db_sn_map:
                db_conflict_fields.append("serial_number")
                db_dup_errors.append(
                    ImportRowError(
                        row=row_num,
                        hostname=hostname,
                        management_ip=mgmt_ip or mgmt_ip_raw,
                        field="设备序列号",
                        error_type="db_duplicate",
                        message=f"设备序列号 '{sn}' 在数据库中已存在",
                    )
                )

            cleaned = {
                "hostname": hostname,
                "management_ip": mgmt_ip,
                "vendor": vendor,
                "model": model,
                "device_type": device_type,
                "device_role": clean_cell_str(raw.get("device_role")),
                "site": clean_cell_str(raw.get("site")),
                "region": clean_cell_str(raw.get("region")),
                "building": clean_cell_str(raw.get("building")),
                "room": clean_cell_str(raw.get("room")),
                "rack": clean_cell_str(raw.get("rack")),
                "rack_position": clean_cell_str(raw.get("rack_position")),
                "serial_number": sn,
                "software_version": clean_cell_str(raw.get("software_version")),
                "hardware_version": clean_cell_str(raw.get("hardware_version")),
                "management_protocol": clean_cell_str(raw.get("management_protocol")) or "SSH",
                "management_port": port or 22,
                "automation_platform": clean_cell_str(raw.get("automation_platform")),
                "status": clean_cell_str(raw.get("status")) or "in_use",
                "online_status": clean_cell_str(raw.get("online_status")) or "unknown",
                "purchase_date": purchase_date.isoformat() if purchase_date else None,
                "warranty_expiry_date": warranty_date.isoformat() if warranty_date else None,
                "responsible_person": clean_cell_str(raw.get("responsible_person")),
                "department": clean_cell_str(raw.get("department")),
                "description": clean_cell_str(raw.get("description")),
            }

            if row_errors:
                entry_status = "invalid"
                all_errors.extend(row_errors)
                all_errors.extend(db_dup_errors)
            elif db_dup_errors:
                entry_status = "db_duplicate"
                all_errors.extend(db_dup_errors)
            else:
                entry_status = "valid"

            parsed_entries.append(
                {
                    "row": row_num,
                    "data": cleaned,
                    "status": entry_status,
                    "db_conflict_fields": db_conflict_fields,
                    "errors": [e.model_dump() for e in (row_errors + db_dup_errors)],
                }
            )

        return parsed_entries, all_errors

    def preview_import(
        self,
        *,
        file_name: str,
        file_bytes: bytes,
        operator: User,
        client_ip: str | None = None,
    ) -> ImportPreviewResponse:
        """预检查阶段：完整校验但不写入 network_devices，将暂存数据存入数据库供多实例共享确认"""
        self.cleanup_expired_tasks()

        raw_rows = self._validate_upload_and_parse(file_name, file_bytes)
        parsed_entries, errors = self._validate_rows_against_db(raw_rows)

        valid_entries = [e for e in parsed_entries if e["status"] == "valid"]
        dup_entries = [e for e in parsed_entries if e["status"] == "db_duplicate"]
        invalid_entries = [e for e in parsed_entries if e["status"] == "invalid"]

        now = datetime.now(timezone.utc)
        task_no = f"IMP-{now.strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:6].upper()}"
        expires_at = now + timedelta(hours=settings.IMPORT_STAGING_TTL_HOURS)

        task = ImportTask(
            task_no=task_no,
            file_name=file_name,
            file_size=len(file_bytes),
            import_mode="preview",
            status="previewed",
            total_rows=len(parsed_entries),
            success_rows=0,
            failed_rows=len(invalid_entries) + len(dup_entries),
            error_details=[e.model_dump() for e in errors] if errors else None,
            staging_data=parsed_entries,
            expires_at=expires_at,
            operator_id=operator.id,
            operator_name=operator.real_name,
            started_at=now,
        )
        self.task_repo.create(task)
        self.audit.record(
            module="Excel导入",
            action=f"预检查设备导入文件: {file_name} (共 {len(parsed_entries)} 行)",
            http_method="POST",
            request_path="/api/v1/import-export/preview",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"task_no": task_no, "file_name": file_name, "total_rows": len(parsed_entries)},
        )
        self.db.commit()

        return ImportPreviewResponse(
            task_no=task_no,
            file_name=file_name,
            total_rows=len(parsed_entries),
            valid_rows=len(valid_entries),
            duplicate_rows=len(dup_entries),
            invalid_rows=len(invalid_entries),
            can_confirm=(len(valid_entries) + len(dup_entries)) > 0,
            errors=errors,
            preview_items=[e["data"] for e in valid_entries[:20]],
        )

    def _hydrate_dates(self, data: dict[str, Any]) -> dict[str, Any]:
        hydrated = dict(data)
        for field in ("purchase_date", "warranty_expiry_date"):
            val = hydrated.get(field)
            if isinstance(val, str) and val:
                hydrated[field] = date.fromisoformat(val)
        return hydrated

    def confirm_import(
        self,
        payload: ImportConfirmRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> ImportConfirmResponse:
        """用户确认后通过数据库原子状态抢占执行导入，防止并发重复确认与跨用户越权"""
        task = self.task_repo.get_by_task_no(payload.task_no)
        if not task:
            raise NotFoundException(f"导入任务不存在: {payload.task_no}")

        # 1. 操作人隔离校验
        self._assert_task_access(task, operator)

        # 2. 检查暂存过期状态
        now = datetime.now(timezone.utc)
        if task.status == "previewed" and task.expires_at and _as_utc(task.expires_at) <= now:
            task.status = "expired"
            task.staging_data = None
            task.finished_at = now
            self.db.commit()
            raise AppException("预检任务已过期，请重新上传文件预检", code=40050)

        if task.status != "previewed":
            if task.status == "processing":
                raise ConflictException("该导入任务正在执行中，请勿重复提交")
            raise AppException(f"导入任务当前状态为 '{task.status}'，不可重复确认", code=40049)

        if not task.staging_data:
            task.status = "expired"
            task.finished_at = now
            self.db.commit()
            raise AppException("预检暂存数据已过期或丢失，请重新上传文件预检", code=40050)

        parsed_entries: list[dict[str, Any]] = list(task.staging_data)
        strategy = payload.duplicate_strategy

        # 3. 原子状态抢占：UPDATE import_tasks SET status='processing'
        #    WHERE task_no=:no AND status='previewed' AND (expires_at IS NULL OR expires_at > :now)
        claim_time = datetime.now(timezone.utc)
        claimed = self.task_repo.claim_for_processing(payload.task_no, strategy, now=claim_time)
        self.db.commit()
        if claimed == 0:
            latest = self.task_repo.get_by_task_no(payload.task_no)
            if latest and latest.expires_at and _as_utc(latest.expires_at) <= claim_time:
                if latest.status == "previewed":
                    latest.status = "expired"
                    latest.staging_data = None
                    latest.finished_at = claim_time
                    self.db.commit()
                raise AppException("预检任务已过期，请重新上传文件预检", code=40050)
            raise ConflictException("该导入任务正在执行或已被处理，不可重复确认")

        # 重新加载已抢占的任务对象
        task = self.task_repo.get_by_task_no(payload.task_no)
        assert task is not None

        try:
            final_errors: list[ImportRowError] = []
            for entry in parsed_entries:
                if entry["status"] == "invalid":
                    for err in entry.get("errors", []):
                        final_errors.append(ImportRowError(**err))

            # reject 策略：存在任何校验错误或数据库重复则整批拒绝
            if strategy == "reject":
                has_dup = any(e["status"] == "db_duplicate" for e in parsed_entries)
                if final_errors or has_dup:
                    for entry in parsed_entries:
                        if entry["status"] == "db_duplicate":
                            for err in entry.get("errors", []):
                                final_errors.append(ImportRowError(**err))
                    task.status = "failed"
                    task.success_rows = 0
                    task.failed_rows = len(
                        [e for e in parsed_entries if e["status"] in {"invalid", "db_duplicate"}]
                    )
                    task.error_details = [e.model_dump() for e in final_errors]
                    task.staging_data = None
                    task.finished_at = datetime.now(timezone.utc)
                    self.audit.record(
                        module="Excel导入",
                        action=f"确认导入被整批拒绝: {task.task_no}",
                        http_method="POST",
                        request_path="/api/v1/import-export/confirm",
                        user_id=operator.id,
                        username=operator.username,
                        client_ip=client_ip,
                        request_params=payload.model_dump(),
                        status_code=200,
                        is_success=False,
                        error_message="存在校验失败或重复数据，按 reject 策略整批拒绝",
                    )
                    self.db.commit()
                    return ImportConfirmResponse(
                        task_no=task.task_no,
                        status=task.status,
                        import_mode=strategy,
                        total_rows=task.total_rows,
                        created_rows=0,
                        updated_rows=0,
                        skipped_rows=0,
                        failed_rows=task.failed_rows,
                        has_error_report=bool(final_errors),
                        errors=final_errors,
                    )

            created_rows = 0
            updated_rows = 0
            skipped_rows = 0
            failed_rows = len([e for e in parsed_entries if e["status"] == "invalid"])
            reason = payload.change_reason or f"Excel 批量导入 ({task.task_no})"

            for entry in parsed_entries:
                if entry["status"] == "invalid":
                    continue

                row_num = entry["row"]
                row_data = self._hydrate_dates(entry["data"])

                by_host = self.device_repo.get_active_by_hostname(row_data["hostname"])
                by_ip = self.device_repo.get_active_by_ip(row_data["management_ip"])
                by_sn = (
                    self.device_repo.get_active_by_sn(row_data["serial_number"])
                    if row_data.get("serial_number")
                    else None
                )
                matched_devices = {d.id: d for d in (by_host, by_ip, by_sn) if d is not None}

                if not matched_devices:
                    device = NetworkDevice(**row_data)
                    self.device_repo.create(device)
                    self.device_repo.add_change_log(
                        AssetChangeLog(
                            device_id=device.id,
                            device_hostname=device.hostname,
                            device_ip=device.management_ip,
                            change_type="IMPORT",
                            changed_fields=[k for k, v in _snapshot_device(device).items() if v is not None],
                            before_data=None,
                            after_data=_snapshot_device(device),
                            change_reason=reason,
                            operator_id=operator.id,
                            operator_name=operator.real_name,
                        )
                    )
                    created_rows += 1
                    continue

                if strategy == "skip":
                    skipped_rows += 1
                    final_errors.append(
                        ImportRowError(
                            row=row_num,
                            hostname=row_data["hostname"],
                            management_ip=row_data["management_ip"],
                            field="设备名称/管理IP",
                            error_type="db_duplicate",
                            message="数据库中已存在相同资产，已按 skip 策略跳过",
                        )
                    )
                    continue

                if strategy == "update":
                    if len(matched_devices) > 1:
                        failed_rows += 1
                        final_errors.append(
                            ImportRowError(
                                row=row_num,
                                hostname=row_data["hostname"],
                                management_ip=row_data["management_ip"],
                                field="设备名称/管理IP/序列号",
                                error_type="db_duplicate",
                                message="该行唯一键分别命中多台不同的已有设备，无法自动更新",
                            )
                        )
                        continue

                    target = next(iter(matched_devices.values()))
                    before_snapshot = _snapshot_device(target)
                    changed_fields: list[str] = []
                    before_diff: dict[str, Any] = {}
                    after_diff: dict[str, Any] = {}

                    for field, new_val in row_data.items():
                        if new_val is None:
                            continue
                        old_val = getattr(target, field)
                        if old_val != new_val:
                            setattr(target, field, new_val)
                            if field in TRACKED_DEVICE_FIELDS:
                                changed_fields.append(field)
                                before_diff[field] = before_snapshot[field]
                                after_diff[field] = _to_json_safe(new_val)

                    if changed_fields:
                        target.version += 1
                        self.device_repo.add_change_log(
                            AssetChangeLog(
                                device_id=target.id,
                                device_hostname=target.hostname,
                                device_ip=target.management_ip,
                                change_type="IMPORT",
                                changed_fields=changed_fields,
                                before_data=before_diff,
                                after_data=after_diff,
                                change_reason=f"{reason} (覆盖更新)",
                                operator_id=operator.id,
                                operator_name=operator.real_name,
                            )
                        )
                    updated_rows += 1

            task.status = "completed"
            task.success_rows = created_rows + updated_rows
            task.failed_rows = failed_rows
            task.error_details = [e.model_dump() for e in final_errors] if final_errors else None
            task.staging_data = None
            task.finished_at = datetime.now(timezone.utc)

            self.audit.record(
                module="Excel导入",
                action=(
                    f"完成设备批量导入: {task.task_no} "
                    f"(新增 {created_rows} / 更新 {updated_rows} / 跳过 {skipped_rows} / 失败 {failed_rows})"
                ),
                http_method="POST",
                request_path="/api/v1/import-export/confirm",
                user_id=operator.id,
                username=operator.username,
                client_ip=client_ip,
                request_params=payload.model_dump(),
            )
            self.db.commit()

            return ImportConfirmResponse(
                task_no=task.task_no,
                status=task.status,
                import_mode=strategy,
                total_rows=task.total_rows,
                created_rows=created_rows,
                updated_rows=updated_rows,
                skipped_rows=skipped_rows,
                failed_rows=failed_rows,
                has_error_report=bool(final_errors),
                errors=final_errors,
            )
        except IntegrityError as exc:
            self.db.rollback()
            failed_task = self.task_repo.get_by_task_no(payload.task_no)
            if failed_task:
                failed_task.status = "failed"
                failed_task.staging_data = None
                failed_task.finished_at = datetime.now(timezone.utc)
                self.db.commit()
            raise ConflictException("批量导入过程中发生并发唯一性冲突，请重新预检后提交") from exc
        except Exception:
            self.db.rollback()
            failed_task = self.task_repo.get_by_task_no(payload.task_no)
            if failed_task and failed_task.status == "processing":
                failed_task.status = "failed"
                failed_task.staging_data = None
                failed_task.finished_at = datetime.now(timezone.utc)
                self.db.commit()
            raise

    def list_tasks(
        self,
        *,
        operator: User,
        status: str | None = None,
        operator_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ImportTask], int]:
        self.cleanup_expired_tasks()
        scoped_operator_id = None if self._can_manage_all_tasks(operator) else operator.id
        return self.task_repo.list_tasks(
            status=status,
            operator_id=scoped_operator_id,
            operator_name=operator_name,
            page=page,
            page_size=page_size,
        )

    def get_task(self, task_no: str, operator: User) -> ImportTask:
        task = self.task_repo.get_by_task_no(task_no)
        if not task:
            raise NotFoundException(f"导入任务不存在: {task_no}")
        self._assert_task_access(task, operator)
        return task

    def generate_error_report(self, task_no: str, operator: User) -> bytes:
        task = self.get_task(task_no, operator=operator)
        if not task.error_details:
            raise AppException("该导入任务没有错误明细可下载", code=40051)
        return build_error_report_bytes(task.error_details)

    def export_devices_stream(
        self,
        filters: DeviceExportRequest,
        operator: User,
        client_ip: str | None = None,
    ):
        """使用 COUNT 聚合记录审计，并通过主键游标分批流式读取设备，避免全表加载至内存"""
        stmt = self.device_repo.build_filter_stmt(**filters.model_dump())
        total_count = self.device_repo.count_by_stmt(stmt)

        self.audit.record(
            module="Excel导出",
            action=f"导出网络设备资产清单 (共 {total_count} 台)",
            http_method="POST",
            request_path="/api/v1/import-export/export",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=filters.model_dump(mode="json", exclude_none=True),
        )
        self.db.commit()

        device_cursor = self.device_repo.iter_devices_by_cursor(
            stmt, batch_size=settings.EXCEL_EXPORT_BATCH_SIZE
        )
        return stream_devices_excel(device_cursor)
