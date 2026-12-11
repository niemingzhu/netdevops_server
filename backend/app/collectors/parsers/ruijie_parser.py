from __future__ import annotations

from app.collectors.parsers.base_parser import (
    BaseVendorParser,
    first_non_empty,
    parse_with_ntc_or_custom,
)


class RuijieParser(BaseVendorParser):
    vendor = "Ruijie"
    ntc_platform = "ruijie_os"

    def parse_version(self, raw_output: str, command: str = "show version") -> dict[str, str | None]:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="ruijie/ruijie_show_version.textfsm",
        )
        if not rows:
            return {"model": None, "software_version": None, "serial_number": None, "hardware_version": None}
        row = rows[0]
        return {
            "model": first_non_empty(row, "model", "hardware"),
            "software_version": first_non_empty(row, "software_version", "version"),
            "serial_number": first_non_empty(row, "serial_number", "serial"),
            "hardware_version": first_non_empty(row, "hardware_version"),
        }

    def parse_cpu(self, raw_output: str, command: str = "show cpu") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="ruijie/ruijie_show_cpu.textfsm",
        )
        if not rows:
            return None
        return self._normalize_pct(first_non_empty(rows[0], "cpu_1min", "cpu_5sec", "cpu_5min"))

    def parse_memory(self, raw_output: str, command: str = "show memory") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="ruijie/ruijie_show_memory.textfsm",
        )
        if not rows:
            return None
        row = rows[0]
        pct = self._normalize_pct(row.get("memory_usage"))
        if pct is not None:
            return pct
        return self._compute_mem(
            used=row.get("used_kb"),
            total=row.get("total_kb"),
            free=row.get("free_kb"),
        )
