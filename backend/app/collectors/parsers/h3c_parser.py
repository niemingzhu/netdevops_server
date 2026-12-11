from __future__ import annotations

from app.collectors.parsers.base_parser import (
    BaseVendorParser,
    first_non_empty,
    parse_with_ntc_or_custom,
)


class H3CParser(BaseVendorParser):
    vendor = "H3C"
    ntc_platform = "hp_comware"

    def parse_version(self, raw_output: str, command: str = "display version") -> dict[str, str | None]:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="h3c/h3c_display_version.textfsm",
        )
        if not rows:
            return {"model": None, "software_version": None, "serial_number": None, "hardware_version": None}
        row = rows[0]
        return {
            "model": first_non_empty(row, "model", "hardware"),
            "software_version": first_non_empty(row, "software_version", "version", "release"),
            "serial_number": first_non_empty(row, "serial_number", "serial"),
            "hardware_version": first_non_empty(row, "hardware_version"),
        }

    def parse_serial(self, raw_output: str, command: str = "display device manuinfo") -> str | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="h3c/h3c_display_manuinfo.textfsm",
        )
        if not rows:
            return None
        return first_non_empty(rows[0], "serial_number", "device_serial_number")

    def parse_cpu(self, raw_output: str, command: str = "display cpu-usage") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="h3c/h3c_display_cpu.textfsm",
        )
        if not rows:
            return None
        return self._normalize_pct(first_non_empty(rows[0], "cpu_1min", "cpu_5sec", "cpu_5min"))

    def parse_memory(self, raw_output: str, command: str = "display memory") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="h3c/h3c_display_memory.textfsm",
        )
        if not rows:
            return None
        for row in rows:
            used_pct = self._normalize_pct(row.get("used_ratio"))
            if used_pct is not None:
                return used_pct
            calc = self._compute_mem(
                used=row.get("used_kb"),
                total=row.get("total_kb"),
                free=row.get("free_kb"),
            )
            if calc is not None:
                return calc
            free_pct = self._normalize_pct(row.get("free_ratio"))
            if free_pct is not None:
                return self._normalize_pct(100.0 - free_pct)
        return None
