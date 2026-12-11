from __future__ import annotations

import json
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import openpyxl
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exception_handlers import AppException, NotFoundException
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

STAGING_DIR = Path("storage/import_staging")


class ExcelService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.device_repo = DeviceRepository(db)
        self.task_repo = ImportTaskRepository(db)
        self.audit = AuditService(db)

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

    def _validate_upload_and_parse(
        self, file_name: str, file_bytes: bytes
    ) -> list[tuple[int, dict[str, Any]]]:
        """校验文件后缀、大小、工作表、表头与最大行数，返回 [(excel_row_num, raw_dict), ...]"""
        if not file_name or not file_name.lower().endswith(".xlsx"):
            raise AppException("仅支持 .xlsx 格式的 Excel 文件", code=40040)

        max_bytes = settings.EXCEL_MAX_FILE_SIZE_MB * 1024 * 1024
        if len(file_bytes) == 0:
            raise AppException("上传的 Excel 文件为空", code=40041)
        if len(file_bytes) > max_bytes:
            raise AppException(
                f"文件大小超过限制（最大允许 {settings.EXCEL_MAX_FILE_SIZE_MB} MB）",
                code=40042,
            )

        try:
            wb = openpyxl.load_workbook(BytesIO(file_bytes), read_only=True, data_only=True)
        except Exception as exc:
            raise AppException(f"无法解析 Excel 文件，请确认文件未损坏: {exc}", code=40043) from exc

        sheet_names = [s for s in wb.sheetnames if not s.startswith("_") and s != "填表说明"]
        wb.close()
        if not sheet_names:
            raise AppException("Excel 文件中未找到有效的数据工作表", code=40044)

        target_sheet = sheet_names[0]
        try:
            df = pd.read_excel(BytesIO(file_bytes), sheet_name=target_sheet, engine="openpyxl", dtype=object)
        except Exception as exc:
            raise AppException(f"读取工作表 '{target_sheet}' 失败: {exc}", code=40045) from exc

        if df.empty:
            raise AppException("Excel 数据工作表中没有任何数据行", code=40046)

        if len(df) > settings.EXCEL_MAX_IMPORT_ROWS:
            raise AppException(
                f"单次导入行数 ({len(df)}) 超过系统限制 ({settings.EXCEL_MAX_IMPORT_ROWS} 行)",
                code=40047,
            )

        # 表头映射与必填列检查
        mapped_cols: dict[str, str] = {}
        for raw_col in df.columns:
            col_name = str(raw_col).strip()
            if col_name in HEADER_TO_FIELD:
                mapped_cols[raw_col] = HEADER_TO_FIELD[col_name]

        present_fields = set(mapped_cols.values())
        missing_required = [f for f in REQUIRED_FIELDS if f not in present_fields]
        if missing_required:
            missing_labels = [FIELD_TO_HEADER.get(f, f) for f in missing_required]
            raise AppException(
                f"Excel 缺少必填表头列: {', '.join(missing_labels)}",
                code=40048,
            )

        rows: list[tuple[int, dict[str, Any]]] = []
        for idx, record in enumerate(df.to_dict(orient="records"), start=2):
            normalized: dict[str, Any] = {}
            has_any_value = False
            for raw_col, field in mapped_cols.items():
                val = record.get(raw_col)
                if clean_cell_str(val) is not None or isinstance(val, (date, datetime)):
                    has_any_value = True
                normalized[field] = val
            if has_any_value:
                rows.append((idx, normalized))

        if not rows:
            raise AppException("Excel 工作表中不包含有效的非空数据行", code=40046)

        return rows

    def _validate_rows_against_db(
        self, raw_rows: list[tuple[int, dict[str, Any]]]
    ) -> tuple[list[dict[str, Any]], list[ImportRowError]]:
        """
        逐行校验字段格式、文件内查重与数据库查重。
        返回: (parsed_entries, errors)
        每个 parsed_entry 结构:
        {
            "row": int,
            "data": dict[str, Any],
            "status": "valid" | "db_duplicate" | "invalid",
            "db_conflict_fields": list[str],
            "errors": list[dict],
        }
        """
        # 一次性预加载数据库中活跃设备的唯一键，避免 N+1 查询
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
            cleaned: dict[str, Any] = {}

            hostname = clean_cell_str(raw.get("hostname"))
            mgmt_ip_raw = clean_cell_str(raw.get("management_ip"))
            vendor = clean_cell_str(raw.get("vendor"))
            model = clean_cell_str(raw.get("model"))
            device_type = clean_cell_str(raw.get("device_type"))

            # 1. 必填字段校验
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

            # 2. IP 格式校验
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

            # 3. 端口与日期校验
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

            # 4. 文件内部重复检查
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

            # 5. 数据库已有资产重复检查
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

    def _staging_path(self, task_no: str) -> Path:
        STAGING_DIR.mkdir(parents=True, exist_ok=True)
        return STAGING_DIR / f"{task_no}.json"

    def preview_import(
        self,
        *,
        file_name: str,
        file_bytes: bytes,
        operator: User,
        client_ip: str | None = None,
    ) -> ImportPreviewResponse:
        """预检查阶段：完整校验但不写入 network_devices，生成暂存任务供确认"""
        raw_rows = self._validate_upload_and_parse(file_name, file_bytes)
        parsed_entries, errors = self._validate_rows_against_db(raw_rows)

        valid_entries = [e for e in parsed_entries if e["status"] == "valid"]
        dup_entries = [e for e in parsed_entries if e["status"] == "db_duplicate"]
        invalid_entries = [e for e in parsed_entries if e["status"] == "invalid"]

        task_no = f"IMP-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:6].upper()}"
        self._staging_path(task_no).write_text(
            json.dumps(parsed_entries, ensure_ascii=False), encoding="utf-8"
        )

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
            operator_id=operator.id,
            operator_name=operator.real_name,
            started_at=datetime.now(timezone.utc),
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
        """用户确认后正式执行导入，支持 skip / update / reject 三种重复策略"""
        task = self.task_repo.get_by_task_no(payload.task_no)
        if not task:
            raise NotFoundException(f"导入任务不存在: {payload.task_no}")
        if task.status != "previewed":
            raise AppException(f"导入任务当前状态为 '{task.status}'，不可重复确认", code=40049)

        staging_file = self._staging_path(payload.task_no)
        if not staging_file.exists():
            raise AppException("预检暂存数据已过期或丢失，请重新上传文件预检", code=40050)

        parsed_entries: list[dict[str, Any]] = json.loads(staging_file.read_text(encoding="utf-8"))
        strategy = payload.duplicate_strategy
        task.import_mode = strategy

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
                staging_file.unlink(missing_ok=True)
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

            # 实时查询数据库防止预检与确认之间发生并发变更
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

            # 命中已有数据库资产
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
        staging_file.unlink(missing_ok=True)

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

    def list_tasks(
        self,
        *,
        status: str | None = None,
        operator_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ImportTask], int]:
        return self.task_repo.list_tasks(
            status=status,
            operator_name=operator_name,
            page=page,
            page_size=page_size,
        )

    def get_task(self, task_no: str) -> ImportTask:
        task = self.task_repo.get_by_task_no(task_no)
        if not task:
            raise NotFoundException(f"导入任务不存在: {task_no}")
        return task

    def generate_error_report(self, task_no: str) -> bytes:
        task = self.get_task(task_no)
        if not task.error_details:
            raise AppException("该导入任务没有错误明细可下载", code=40051)
        return build_error_report_bytes(task.error_details)

    def export_devices_stream(
        self,
        filters: DeviceExportRequest,
        operator: User,
        client_ip: str | None = None,
    ):
        stmt = self.device_repo.build_filter_stmt(**filters.model_dump())
        devices = list(self.db.scalars(stmt.order_by(NetworkDevice.id.desc())).all())

        self.audit.record(
            module="Excel导出",
            action=f"导出网络设备资产清单 (共 {len(devices)} 台)",
            http_method="POST",
            request_path="/api/v1/import-export/export",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=filters.model_dump(mode="json", exclude_none=True),
        )
        self.db.commit()
        return stream_devices_excel(devices)
