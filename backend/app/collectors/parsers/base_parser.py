from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import textfsm
from ntc_templates.parse import parse_output as ntc_parse_output

from app.collectors.base import compute_memory_usage, normalize_percentage

logger = logging.getLogger("netops.collectors.parser")

TEMPLATES_ROOT = Path(__file__).resolve().parent.parent / "templates"

# 常见命令不支持/错误输出的关键词，用于区分“命令不支持”与“空结果”
CLI_ERROR_MARKERS = (
    "unrecognized command",
    "invalid input detected",
    "incomplete command",
    "ambiguous command",
    "unknown command",
    "error: unrecognized",
    "% wrong parameter",
    "% unknown command",
)


def is_cli_command_error(output: str | None) -> bool:
    if not output:
        return False
    lowered = output.lower()
    return any(marker in lowered for marker in CLI_ERROR_MARKERS)


def parse_with_ntc_or_custom(
    *,
    platform: str,
    command: str,
    raw_output: str,
    custom_template_relpath: str | None = None,
) -> list[dict[str, Any]]:
    """
    优先调用 ntc-templates 标准模板解析；若无匹配模板或解析为空，
    则回退至项目内置的厂商自定义 TextFSM 模板。
    """
    if not raw_output or not raw_output.strip() or is_cli_command_error(raw_output):
        return []

    # 1. 优先尝试 ntc-templates
    ntc_rows: list[dict[str, Any]] = []
    try:
        parsed = ntc_parse_output(platform=platform, command=command, data=raw_output)
        if parsed:
            ntc_rows = [{k.lower(): v for k, v in row.items()} for row in parsed]
    except Exception:
        pass

    # 2. 解析自定义 TextFSM 模板（若 ntc 未命中，或用于补齐 ntc 缺失字段）
    custom_rows: list[dict[str, Any]] = []
    if custom_template_relpath:
        tpl_path = TEMPLATES_ROOT / custom_template_relpath
        if tpl_path.exists():
            try:
                with tpl_path.open("r", encoding="utf-8") as fh:
                    fsm = textfsm.TextFSM(fh)
                    rows = fsm.ParseTextToDicts(raw_output)
                if rows:
                    custom_rows = [{k.lower(): v for k, v in row.items()} for row in rows]
            except Exception as exc:
                logger.debug("自定义 TextFSM 模板 %s 解析异常: %s", custom_template_relpath, exc)

    if ntc_rows and custom_rows:
        merged = dict(ntc_rows[0])
        for k, v in custom_rows[0].items():
            cur = merged.get(k)
            if (cur is None or cur == "" or cur == []) and v not in (None, "", []):
                merged[k] = v
        return [merged, *ntc_rows[1:]]

    return ntc_rows or custom_rows


def first_non_empty(row: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        val = row.get(key)
        if isinstance(val, list):
            for item in val:
                if item and str(item).strip():
                    return str(item).strip()
        elif val is not None and str(val).strip():
            return str(val).strip()
    return None


class BaseVendorParser:
    """厂商输出解析器基类，负责将多条命令原始输出标准化为统一字段字典"""

    vendor: str = "generic"
    ntc_platform: str = "cisco_ios"

    def parse_version(self, raw_output: str, command: str = "show version") -> dict[str, str | None]:
        return {
            "model": None,
            "software_version": None,
            "serial_number": None,
            "hardware_version": None,
        }

    def parse_serial(self, raw_output: str, command: str = "") -> str | None:
        return None

    def parse_cpu(self, raw_output: str, command: str = "") -> float | None:
        return None

    def parse_memory(self, raw_output: str, command: str = "") -> float | None:
        return None

    @staticmethod
    def _normalize_pct(val: Any) -> float | None:
        return normalize_percentage(val)

    @staticmethod
    def _compute_mem(used: Any, total: Any, free: Any = None) -> float | None:
        return compute_memory_usage(used=used, total=total, free=free)
