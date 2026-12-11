from __future__ import annotations

from app.collectors.parsers.base_parser import BaseVendorParser
from app.collectors.parsers.cisco_parser import CiscoParser
from app.collectors.parsers.h3c_parser import H3CParser
from app.collectors.parsers.huawei_parser import HuaweiParser
from app.collectors.parsers.ruijie_parser import RuijieParser

_PARSER_MAP: dict[str, BaseVendorParser] = {
    "huawei": HuaweiParser(),
    "h3c": H3CParser(),
    "cisco": CiscoParser(),
    "ruijie": RuijieParser(),
}


def register_vendor_parser(vendor_key: str, parser: BaseVendorParser) -> None:
    _PARSER_MAP[vendor_key.strip().lower()] = parser


def get_vendor_parser(vendor: str | None) -> BaseVendorParser:
    key = (vendor or "").strip().lower()
    return _PARSER_MAP.get(key, CiscoParser())


__all__ = [
    "BaseVendorParser",
    "HuaweiParser",
    "H3CParser",
    "CiscoParser",
    "RuijieParser",
    "register_vendor_parser",
    "get_vendor_parser",
]
