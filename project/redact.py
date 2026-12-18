"""Deterministic redaction applied to every memory write made by dreaming.

Extend the patterns for your domain (ID numbers, case numbers, account numbers...).
Code is the last line of defence; the memory policy in memory_policy.md is the first.
"""
from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<![\w-])\+?\d[\d\s().-]{7,}\d(?![\w-])")
# Never redact what memory needs for provenance: ISO dates and run-id timestamps.
KEEP = re.compile(r"\d{4}-\d{2}-\d{2}|\d{8}-\d{6}")


def _phone(m: re.Match) -> str:
    return m.group(0) if KEEP.fullmatch(m.group(0).strip()) else "[phone]"


def redact(text: str) -> str:
    text = EMAIL.sub("[email]", text)
    return PHONE.sub(_phone, text)
