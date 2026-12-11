from __future__ import annotations

import ipaddress
import tempfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from io import BytesIO
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

# Excel 公式注入高危前缀字符
FORMULA_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class ExcelColumnDef:
    field: str
    header: str
    required: bool = False
    width: int = 18
    date_format: str | None = None
    example: Any = ""


# 标准导入导出列定义（中文表头 <-> 模型字段）
DEVICE_IMPORT_COLUMNS: tuple[ExcelColumnDef, ...] = (
    ExcelColumnDef("hostname", "设备名称*", required=True, width=22, example="GZ-HQ-SW01"),
    ExcelColumnDef("management_ip", "管理IP*", required=True, width=18, example="10.10.1.1"),
    ExcelColumnDef("vendor", "设备厂商*", required=True, width=14, example="Huawei"),
    ExcelColumnDef("model", "设备型号*", required=True, width=20, example="S5735-L48T4S-A1"),
    ExcelColumnDef("device_type", "设备类型*", required=True, width=14, example="switch"),
    ExcelColumnDef("device_role", "设备角色", width=16, example="access_switch"),
    ExcelColumnDef("site", "所属站点", width=20, example="广州总部数据中心"),
    ExcelColumnDef("region", "所属区域", width=14, example="华南区"),
    ExcelColumnDef("building", "所属建筑", width=14, example="A座"),
    ExcelColumnDef("room", "所属机房", width=16, example="3F核心机房"),
    ExcelColumnDef("rack", "所属机柜", width=12, example="A01"),
    ExcelColumnDef("rack_position", "机柜U位", width=12, example="U10-U12"),
    ExcelColumnDef("serial_number", "设备序列号", width=22, example="2102351GTH10J8000099"),
    ExcelColumnDef("software_version", "软件版本", width=20, example="V200R022C00SPC500"),
    ExcelColumnDef("hardware_version", "硬件版本", width=14, example="VER.B"),
    ExcelColumnDef("management_protocol", "管理协议", width=12, example="SSH"),
    ExcelColumnDef("management_port", "管理端口", width=12, example=22),
    ExcelColumnDef("automation_platform", "自动化驱动", width=16, example="huawei"),
    ExcelColumnDef("status", "资产状态", width=12, example="in_use"),
    ExcelColumnDef("online_status", "在线状态", width=12, example="online"),
    ExcelColumnDef("purchase_date", "采购日期", width=14, date_format="yyyy-mm-dd", example="2025-06-01"),
    ExcelColumnDef("warranty_expiry_date", "保修到期日期", width=16, date_format="yyyy-mm-dd", example="2028-06-01"),
    ExcelColumnDef("responsible_person", "责任人", width=14, example="张工"),
    ExcelColumnDef("department", "所属部门", width=16, example="网络运维部"),
    ExcelColumnDef("description", "设备描述", width=28, example="核心机房接入交换机"),
)

# 导出在导入列基础上追加只读审计时间列（严禁包含任何凭据密文或密码）
DEVICE_EXPORT_COLUMNS: tuple[ExcelColumnDef, ...] = DEVICE_IMPORT_COLUMNS + (
    ExcelColumnDef("created_at", "创建时间", width=20, date_format="yyyy-mm-dd hh:mm:ss"),
    ExcelColumnDef("updated_at", "更新时间", width=20, date_format="yyyy-mm-dd hh:mm:ss"),
)

# 表头归一化映射（同时兼容带 *、不带 * 及英文字段名）
HEADER_TO_FIELD: dict[str, str] = {}
for _col in DEVICE_IMPORT_COLUMNS:
    HEADER_TO_FIELD[_col.header] = _col.field
    HEADER_TO_FIELD[_col.header.rstrip("*")] = _col.field
    HEADER_TO_FIELD[_col.field] = _col.field

REQUIRED_FIELDS: tuple[str, ...] = tuple(c.field for c in DEVICE_IMPORT_COLUMNS if c.required)
FIELD_TO_HEADER: dict[str, str] = {c.field: c.header.rstrip("*") for c in DEVICE_EXPORT_COLUMNS}


def sanitize_excel_value(value: Any) -> Any:
    """防止 Excel/CSV 公式注入：对以 =、+、-、@、Tab、CR 开头的字符串前置单引号"""
    if isinstance(value, str) and value:
        if value[0] in FORMULA_INJECTION_PREFIXES:
            return "'" + value
    return value


def clean_cell_str(value: Any) -> str | None:
    """将单元格值清洗为去空白字符串，空值或 NaN 返回 None"""
    if value is None:
        return None
    if isinstance(value, float) and value != value:  # NaN
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "nat"}:
        return None
    return text


def parse_excel_date(value: Any) -> tuple[date | None, str | None]:
    """解析 Excel 日期单元格，返回 (date_obj, error_msg)"""
    if value is None:
        return None, None
    if isinstance(value, datetime):
        return value.date(), None
    if isinstance(value, date):
        return value, None
    text = clean_cell_str(value)
    if text is None:
        return None, None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date(), None
        except ValueError:
            continue
    return None, f"日期格式无效 '{text}'，请使用 YYYY-MM-DD 格式"


def parse_excel_port(value: Any, default: int = 22) -> tuple[int | None, str | None]:
    text = clean_cell_str(value)
    if text is None:
        return default, None
    try:
        port = int(float(text))
    except (ValueError, TypeError):
        return None, f"管理端口必须为整数，当前值: '{text}'"
    if port < 1 or port > 65535:
        return None, f"管理端口必须在 1-65535 之间，当前值: {port}"
    return port, None


def validate_ip_str(value: str) -> tuple[str | None, str | None]:
    cleaned = value.strip()
    try:
        ip_obj = ipaddress.ip_address(cleaned)
    except ValueError:
        return None, f"非法的 IP 地址格式: '{value}'"
    if ip_obj.is_unspecified or ip_obj.is_multicast:
        return None, f"管理 IP 不能为未指定地址或组播地址: '{value}'"
    return str(ip_obj), None


def build_device_template_bytes(dict_options: dict[str, list[str]] | None = None) -> bytes:
    """生成带中文表头、必填高亮、下拉数据验证与填表说明的 .xlsx 模板"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "设备资产导入模板"

    header_fill_req = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_fill_opt = PatternFill(start_color="2F75B5", end_color="2F75B5", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    example_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

    for col_idx, col_def in enumerate(DEVICE_IMPORT_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_def.header)
        cell.fill = header_fill_req if col_def.required else header_fill_opt
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(col_idx)].width = col_def.width

        ex_cell = ws.cell(row=2, column=col_idx, value=col_def.example)
        ex_cell.fill = example_fill
        if col_def.date_format:
            ex_cell.number_format = col_def.date_format

    ws.freeze_panes = "A2"

    # 隐藏字典 Sheet 用于下拉验证
    if dict_options:
        ws_dict = wb.create_sheet(title="_dicts")
        ws_dict.sheet_state = "hidden"
        field_to_dict_type = {
            "vendor": "vendor",
            "device_type": "device_type",
            "device_role": "device_role",
            "management_protocol": "mgmt_protocol",
            "status": "asset_status",
            "online_status": "online_status",
        }
        dict_col_idx = 1
        for col_idx, col_def in enumerate(DEVICE_IMPORT_COLUMNS, start=1):
            d_type = field_to_dict_type.get(col_def.field)
            if not d_type or not dict_options.get(d_type):
                continue
            values = dict_options[d_type]
            for r_idx, val in enumerate(values, start=1):
                ws_dict.cell(row=r_idx, column=dict_col_idx, value=val)
            d_letter = get_column_letter(dict_col_idx)
            formula = f"'_dicts'!${d_letter}$1:${d_letter}${len(values)}"
            dv = DataValidation(type="list", formula1=formula, allow_blank=not col_def.required)
            ws.add_data_validation(dv)
            target_letter = get_column_letter(col_idx)
            dv.add(f"{target_letter}2:{target_letter}5001")
            dict_col_idx += 1

    # 填表说明 Sheet
    ws_note = wb.create_sheet(title="填表说明")
    notes = [
        ("字段说明", "要求与示例"),
        ("带 * 号表头", "为必填字段（设备名称、管理IP、设备厂商、设备型号、设备类型）"),
        ("设备名称 / 管理IP / 序列号", "活跃设备中不可重复；导入时可选择跳过、更新或整批拒绝策略"),
        ("日期格式", "采购日期、保修到期日期请使用 YYYY-MM-DD 格式，例如 2026-06-01"),
        ("安全提示", "本模板不包含设备登录密码与 SNMP Community，凭据请在凭据管理模块单独加密维护"),
        ("导入建议", "请先删除第 2 行示例数据后再上传；系统会先执行预检查，确认无误后正式落库"),
    ]
    for r_idx, (k, v) in enumerate(notes, start=1):
        c1 = ws_note.cell(row=r_idx, column=1, value=k)
        c2 = ws_note.cell(row=r_idx, column=2, value=v)
        if r_idx == 1:
            c1.font = Font(bold=True)
            c2.font = Font(bold=True)
    ws_note.column_dimensions["A"].width = 26
    ws_note.column_dimensions["B"].width = 76

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_error_report_bytes(error_details: list[dict[str, Any]]) -> bytes:
    """生成导入错误明细 .xlsx 报告（带防公式注入清洗）"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "导入错误明细"

    headers = [
        ("Excel行号", 12),
        ("设备名称", 22),
        ("管理IP", 18),
        ("错误字段", 18),
        ("错误类型", 16),
        ("错误原因", 52),
    ]
    header_fill = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    for idx, (title, width) in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=idx, value=title)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(idx)].width = width

    for r_idx, err in enumerate(error_details, start=2):
        ws.cell(row=r_idx, column=1, value=err.get("row"))
        ws.cell(row=r_idx, column=2, value=sanitize_excel_value(err.get("hostname") or ""))
        ws.cell(row=r_idx, column=3, value=sanitize_excel_value(err.get("management_ip") or ""))
        ws.cell(row=r_idx, column=4, value=sanitize_excel_value(err.get("field") or ""))
        ws.cell(row=r_idx, column=5, value=sanitize_excel_value(err.get("error_type") or ""))
        ws.cell(row=r_idx, column=6, value=sanitize_excel_value(err.get("message") or ""))

    ws.freeze_panes = "A2"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def stream_devices_excel(devices: Iterable[Any], chunk_size: int = 64 * 1024) -> Iterator[bytes]:
    """
    使用 openpyxl + SpooledTemporaryFile 生成带样式、列宽、日期格式与防公式注入的 .xlsx，
    并以分块流式方式输出，避免大文件常驻内存。
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "网络设备资产清单"

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    for col_idx, col_def in enumerate(DEVICE_EXPORT_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_def.header.rstrip("*"))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(col_idx)].width = col_def.width

    for row_idx, dev in enumerate(devices, start=2):
        for col_idx, col_def in enumerate(DEVICE_EXPORT_COLUMNS, start=1):
            raw_val = getattr(dev, col_def.field, None)
            if isinstance(raw_val, datetime) and raw_val.tzinfo is not None:
                # openpyxl 不支持带 tzinfo 的 datetime，转换为本地无时区时间便于展示
                raw_val = raw_val.replace(tzinfo=None)
            safe_val = sanitize_excel_value(raw_val)
            cell = ws.cell(row=row_idx, column=col_idx, value=safe_val)
            if col_def.date_format and raw_val is not None:
                cell.number_format = col_def.date_format

    ws.freeze_panes = "A2"

    with tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024) as tmp:
        wb.save(tmp)
        tmp.seek(0)
        while True:
            chunk = tmp.read(chunk_size)
            if not chunk:
                break
            yield chunk
