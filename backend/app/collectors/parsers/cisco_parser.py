from __future__ import annotations

from app.collectors.parsers.base_parser import (
    BaseVendorParser,
    first_non_empty,
    parse_with_ntc_or_custom,
)


class CiscoParser(BaseVendorParser):
    vendor = "Cisco"
    ntc_platform = "cisco_ios"

    def parse_version(self, raw_output: str, command: str = "show version") -> dict[str, str | None]:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="cisco/cisco_show_version.textfsm",
        )
        if not rows:
            return {"model": None, "software_version": None, "serial_number": None, "hardware_version": None}
        row = rows[0]
        return {
            "model": first_non_empty(row, "hardware", "model"),
            "software_version": first_non_empty(row, "version", "software_version"),
            "serial_number": first_non_empty(row, "serial", "serial_number"),
            "hardware_version": first_non_empty(row, "hardware_version", "rommon"),
        }

    def parse_cpu(self, raw_output: str, command: str = "show processes cpu") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="cisco/cisco_show_processes_cpu.textfsm",
        )
        if not rows:
            return None
        return self._normalize_pct(
            first_non_empty(rows[0], "cpu_1_min", "cpu_1min", "cpu_5_sec", "cpu_5sec", "cpu_5_min", "cpu_5min")
        )

    def parse_memory(self, raw_output: str, command: str = "show processes memory") -> float | None:
        rows = parse_with_ntc_or_custom(
            platform=self.ntc_platform,
            command=command,
            raw_output=raw_output,
            custom_template_relpath="cisco/cisco_show_processes_memory.textfsm",
        )
        if not rows:
            return None
        row = rows[0]
        return self._compute_mem(
            used=row.get("used"),
            total=row.get("total"),
            free=row.get("free"),
        )
