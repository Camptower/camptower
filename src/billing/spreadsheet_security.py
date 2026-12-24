"""Shared sanitization for untrusted values written to spreadsheet cells."""

from __future__ import annotations

import re
from typing import Any

SPREADSHEET_FORMULA_PREFIXES = ("=", "+", "-", "@")
_ILLEGAL_XLSX_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def safe_spreadsheet_cell(value: Any) -> Any:
    """Remove XML-illegal controls and neutralize formula-like spreadsheet text."""
    if not isinstance(value, str):
        return value
    sanitized = _ILLEGAL_XLSX_CONTROL_CHARS_RE.sub("", value)
    if sanitized.lstrip().startswith(SPREADSHEET_FORMULA_PREFIXES):
        return f"'{sanitized}"
    return sanitized
