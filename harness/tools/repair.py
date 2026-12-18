"""Deterministic repair of tool calls (Niklaus 2026: toolcall_json_repair, loop breaking).

Code fixes like these transfer across models; prompt playbooks often do not.
"""
from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
_TRAILING_COMMA = re.compile(r",\s*([}\]])")


def _close_brackets(text: str) -> str:
    stack: list[str] = []
    in_str = escape = False
    for ch in text:
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack:
            stack.pop()
    if in_str:
        text += '"'
    return text + "".join(reversed(stack))


def coerce_input(raw: Any) -> dict | None:
    """Turn a model-produced tool input into a dict, repairing common JSON damage."""
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        return None
    text = _FENCE.sub("", raw.strip())
    for candidate in (text, _close_brackets(text)):
        candidate = _TRAILING_COMMA.sub(r"\1", candidate)
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        return value if isinstance(value, dict) else None
    return None


class LoopDetector:
    """Counts consecutive identical tool calls so the loop can intervene."""

    def __init__(self, limit: int):
        self.limit = limit
        self._last: str | None = None
        self._count = 0

    def record(self, name: str, input: dict) -> int:
        key = name + json.dumps(input, sort_keys=True, default=str)
        self._count = self._count + 1 if key == self._last else 1
        self._last = key
        return self._count
