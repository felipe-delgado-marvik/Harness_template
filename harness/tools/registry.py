"""Tool registry: typed tools with strict JSON schemas, executed safely.

A tool never raises into the loop: every failure becomes an `is_error` result the
model can read and act on.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from harness.tools.repair import coerce_input


@dataclass
class ToolResult:
    content: str
    is_error: bool = False


@dataclass
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    fn: Callable[[Any], str]


def _inline(node: Any, defs: dict) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            return _inline(copy.deepcopy(defs[node["$ref"].split("/")[-1]]), defs)
        out = {k: _inline(v, defs) for k, v in node.items() if k not in ("title", "default", "$defs")}
        if out.get("type") == "object":
            out.setdefault("properties", {})
            out["additionalProperties"] = False
            out["required"] = list(out["properties"])
        return out
    if isinstance(node, list):
        return [_inline(v, defs) for v in node]
    return node


def strict_schema(model: type[BaseModel]) -> dict:
    """JSON schema accepted by strict tool modes (Anthropic, OpenAI): no refs,
    additionalProperties false and every property required (optional = nullable)."""
    schema = model.model_json_schema()
    return _inline(schema, schema.get("$defs", {}))


class ToolRegistry:
    def __init__(self, tools: list[Tool]):
        self._tools = {t.name: t for t in tools}

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self) -> list[dict]:
        """Sorted by name so the tool block is byte-stable (prompt-cache friendly)."""
        return [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": strict_schema(t.input_model),
                "strict": True,
            }
            for t in (self._tools[n] for n in self.names)
        ]

    def execute(self, name: str, raw_input: Any) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(f"Unknown tool '{name}'. Available tools: {', '.join(self.names)}.", True)
        data = coerce_input(raw_input)
        if data is None:
            return ToolResult(f"Tool '{name}' input is not a JSON object. Send arguments as a JSON object.", True)
        try:
            parsed = tool.input_model.model_validate(data)
        except ValidationError as e:
            problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'input'}: {err['msg']}" for err in e.errors())
            return ToolResult(f"Invalid input for '{name}': {problems}", True)
        try:
            return ToolResult(str(tool.fn(parsed)))
        except Exception as e:  # noqa: BLE001 - surfaced to the model, never raised
            return ToolResult(f"Tool '{name}' failed: {type(e).__name__}: {e}", True)
