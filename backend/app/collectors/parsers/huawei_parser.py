from __future__ import annotations

from app.collectors.parsers.base_parser import (
    BaseVendorParser,
    first_non_empty,
    parse_with_ntc_or_custom,
)


class HuaweiParser(BaseVendorParser):
    vendor = "Huawei"
    ntc_platform = "huawei_vrp"

    def parse_version(self, raw_output: str, command: str = "display version") -> dict[str, str | None]:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="huawei/huawei_display_version.textfsm",
        )
        if not rows:
            return {"model": None, "software_version": None, "serial_number": None, "hardware_version": None}
        row = rows[0]
        return {
            "model": first_non_empty(row, "model", "hardware"),
            "software_version": first_non_empty(row, "software_version", "vrp_version", "version"),
            "serial_number": first_non_empty(row, "serial_number", "serial"),
            "hardware_version": first_non_empty(row, "hardware_version", "pcb_version"),
        }

    def parse_serial(self, raw_output: str, command: str = "display esn") -> str | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="huawei/huawei_display_esn.textfsm",
        )
        if not rows:
            return None
        return first_non_empty(rows[0], "serial_number", "esn", "barcode")

    def parse_cpu(self, raw_output: str, command: str = "display cpu-usage") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="huawei/huawei_display_cpu.textfsm",
        )
        if not rows:
            return None
        return self._normalize_pct(first_non_empty(rows[0], "cpu_usage", "cpu_5sec", "cpu_1min"))

    def parse_memory(self, raw_output: str, command: str = "display memory-usage") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="huawei/huawei_display_memory.textfsm",
        )
        if not rows:
            return None
        for row in rows:
            pct = self._normalize_pct(first_non_empty(row, "memory_usage", "used_ratio"))
            if pct is not None:
                return pct
            calc = self._compute_mem(used=row.get("used_mem"), total=row.get("total_mem"))
            if calc is not None:
                return calc
        return None
