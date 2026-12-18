"""OpenAI Responses API adapter (stateless: store=False, full history replayed).

Reasoning items are kept in `native` and passed back with tool outputs, as the
function-calling guide requires for reasoning models.
"""
from __future__ import annotations

import json
from typing import Any

from harness.config import RoleCfg
from harness.llm.base import LLMResponse, ToolSpec, Turn, Usage, text_block, tool_call_block
from harness.llm.factory import register_provider, require_sdk
from harness.tools.repair import coerce_input


def _to_dict(item: Any) -> dict:
    return item.to_dict() if hasattr(item, "to_dict") else dict(item)


@register_provider("openai")
class OpenAILLM:
    provider = "openai"

    def __init__(self, role_cfg: RoleCfg, max_tokens: int, client: Any = None):
        self.model = role_cfg.model
        self.effort = role_cfg.effort
        self.options = role_cfg.provider_options.get(self.provider, {})
        self.max_tokens = max_tokens
        self.client = client if client is not None else require_sdk("openai", "openai").OpenAI()

    def _input(self, turns: list[Turn]) -> list[dict]:
        items: list[dict] = []
        for t in turns:
            if t.role == "assistant" and t.provider == self.provider and t.native is not None:
                items.extend(t.native)
                continue
            for b in t.blocks:
                if b["type"] == "text":
                    items.append({"role": t.role, "content": b["text"]})
                elif b["type"] == "tool_call":
                    args = b["input"] if isinstance(b["input"], str) else json.dumps(b["input"])
                    items.append({"type": "function_call", "call_id": b["id"], "name": b["name"], "arguments": args})
                elif b["type"] == "tool_result":
                    items.append({"type": "function_call_output", "call_id": b["tool_call_id"], "output": b["content"]})
        return items

    @staticmethod
    def _instructions(system: str, memory_context: str | None) -> str:
        return f"{system}\n\n{memory_context}" if memory_context else system

    def create(self, *, system: str, turns: list[Turn], tools: list[ToolSpec],
               memory_context: str | None = None) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "instructions": self._instructions(system, memory_context),
            "input": self._input(turns),
            "max_output_tokens": self.max_tokens,
            "reasoning": {"effort": self.effort},
            "store": False,
            "include": ["reasoning.encrypted_content"],
            **self.options,
        }
        if tools:
            kwargs["tools"] = [{"type": "function", "name": t.name, "description": t.description,
                                "parameters": t.input_schema, "strict": True} for t in tools]
        return self._normalize(self.client.responses.create(**kwargs))

    def _normalize(self, resp: Any) -> LLMResponse:
        blocks, refused = [], False
        for item in resp.output:
            if item.type == "message":
                for part in item.content:
                    if part.type == "output_text":
                        blocks.append(text_block(part.text))
                    elif part.type == "refusal":
                        refused = True
            elif item.type == "function_call":
                parsed = coerce_input(item.arguments)
                blocks.append(tool_call_block(item.call_id, item.name, parsed if parsed is not None else item.arguments))
        reason = getattr(resp.incomplete_details, "reason", None) if resp.incomplete_details else None
        if refused or reason == "content_filter":
            stop = "refusal"
        elif resp.status == "incomplete" and reason == "max_output_tokens":
            stop = "max_tokens"
        elif any(b["type"] == "tool_call" for b in blocks):
            stop = "tool_use"
        else:
            stop = "end_turn"
        u = resp.usage
        cached = getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
        usage = Usage(input_tokens=(u.input_tokens or 0) - cached, output_tokens=u.output_tokens or 0,
                      cache_read_tokens=cached)
        return LLMResponse(blocks=blocks, stop_reason=stop, usage=usage, model=resp.model,
                           native=[_to_dict(i) for i in resp.output], provider=self.provider)

    def parse(self, *, system: str, user: str, output_model):
        resp = self.client.responses.parse(
            model=self.model, instructions=system, input=[{"role": "user", "content": user}],
            text_format=output_model, max_output_tokens=self.max_tokens,
            reasoning={"effort": self.effort}, store=False,
        )
        if resp.output_parsed is None:
            raise ValueError("Model returned no parsable output (refusal or truncation).")
        return resp.output_parsed
