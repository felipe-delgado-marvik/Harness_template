"""Anthropic Messages API adapter.

Current-model rules applied here: effort is set explicitly, no temperature, no
prefill, no forced tool_choice (strict tools instead), refusals checked via
stop_reason, server-side fallbacks on Opus/Sonnet 5.5.
"""
from __future__ import annotations

from typing import Any

from harness.config import RoleCfg
from harness.llm.base import LLMResponse, ToolSpec, Turn, Usage, text_block, tool_call_block
from harness.llm.factory import register_provider, require_sdk

FALLBACK_BETA = "server-side-fallback-2026-07-01"
CONTEXT_BETA = "context-management-2025-06-27"
FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5")
STOP_MAP = {"end_turn": "end_turn", "stop_sequence": "end_turn", "tool_use": "tool_use",
            "max_tokens": "max_tokens", "model_context_window_exceeded": "context_full",
            "refusal": "refusal", "pause_turn": "pause"}


def _dump(block: Any) -> dict:
    return block.model_dump(mode="json", exclude_none=True)


@register_provider("anthropic")
class AnthropicLLM:
    provider = "anthropic"

    def __init__(self, role_cfg: RoleCfg, max_tokens: int, client: Any = None):
        self.model = role_cfg.model
        self.effort = role_cfg.effort
        self.options = role_cfg.provider_options.get(self.provider, {})
        self.max_tokens = max_tokens
        self.client = client if client is not None else require_sdk("anthropic", "anthropic").Anthropic()

    # -- translation -------------------------------------------------------
    def _messages(self, turns: list[Turn]) -> list[dict]:
        out: list[dict] = []
        for t in turns:
            content = self._content(t)
            if not content:
                continue  # the API rejects empty messages
            if out and out[-1]["role"] == t.role:
                out[-1]["content"] = list(out[-1]["content"]) + content  # keep roles alternating
            else:
                out.append({"role": t.role, "content": content})
        return out

    def _content(self, t: Turn) -> list:
        if t.role == "assistant" and t.provider == self.provider and t.native is not None:
            return list(t.native)
        content = []
        for b in t.blocks:
            if b["type"] == "text":
                content.append({"type": "text", "text": b["text"]})
            elif b["type"] == "tool_call":
                content.append({"type": "tool_use", "id": b["id"], "name": b["name"], "input": b["input"]})
            elif b["type"] == "tool_result":
                content.append({"type": "tool_result", "tool_use_id": b["tool_call_id"],
                                "content": b["content"], "is_error": b["is_error"]})
        return content

    def _system(self, system: str, memory_context: str | None) -> list[dict]:
        blocks = [{"type": "text", "text": system}]
        if memory_context:
            blocks.append({"type": "text", "text": memory_context})
        blocks[-1]["cache_control"] = {"type": "ephemeral"}
        return blocks

    # -- API ---------------------------------------------------------------
    def create(self, *, system: str, turns: list[Turn], tools: list[ToolSpec],
               memory_context: str | None = None) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self._system(system, memory_context),
            "messages": self._messages(turns),
            "output_config": {"effort": self.effort},
            "cache_control": {"type": "ephemeral"},  # automatic caching of the growing history
        }
        if tools:
            kwargs["tools"] = [{"name": t.name, "description": t.description,
                                "input_schema": t.input_schema, "strict": True} for t in tools]
        betas: list[str] = []
        if self.options.get("fallbacks", True) and self.model.startswith(FALLBACK_MODELS):
            betas.append(FALLBACK_BETA)
            kwargs["fallbacks"] = "default"
        if self.options.get("context_editing", False):
            betas.append(CONTEXT_BETA)
            kwargs["context_management"] = {"edits": [{"type": "clear_tool_uses_20250919"}]}
        if betas:
            resp = self.client.beta.messages.create(betas=betas, **kwargs)
        else:
            resp = self.client.messages.create(**kwargs)
        return self._normalize(resp)

    def _normalize(self, resp: Any) -> LLMResponse:
        native = [_dump(b) for b in resp.content]
        blocks = []
        for b in resp.content:
            if b.type == "text":
                blocks.append(text_block(b.text))
            elif b.type == "tool_use":
                blocks.append(tool_call_block(b.id, b.name, b.input))
        u = resp.usage
        usage = Usage(
            input_tokens=getattr(u, "input_tokens", 0) or 0,
            output_tokens=getattr(u, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        )
        return LLMResponse(blocks=blocks, stop_reason=STOP_MAP.get(resp.stop_reason, "end_turn"),
                           usage=usage, model=resp.model, native=native, provider=self.provider)

    def parse(self, *, system: str, user: str, output_model):
        resp = self.client.messages.parse(
            model=self.model, max_tokens=self.max_tokens, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": self.effort}, output_format=output_model,
        )
        if resp.parsed_output is None:
            raise ValueError("Model returned no parsable output (refusal or truncation).")
        return resp.parsed_output
