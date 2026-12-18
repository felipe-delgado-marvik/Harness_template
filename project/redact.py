"""Deterministic redaction applied to every memory write made by dreaming.

Extend the patterns for your domain (ID numbers, case numbers, account numbers...).
Code is the last line of defence; the memory policy in memory_policy.md is the first.
"""
from __future__ import annotations

import re

PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)"), "[phone]"),
]


def redact(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text
