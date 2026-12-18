"""Gemini adapter (google-genai SDK, generate_content).

The model's Content is stored as JSON in `native` and replayed unchanged, which
keeps thought signatures (they can sit on any part, including function calls).
"""
from __future__ import annotations

import uuid
from typing import Any

from harness.config import RoleCfg
from harness.llm.base import LLMResponse, ToolSpec, Turn, Usage, text_block, tool_call_block
from harness.llm.factory import register_provider, require_sdk

REFUSAL_REASONS = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "MODEL_ARMOR"}


@register_provider("gemini")
class GeminiLLM:
    provider = "gemini"

    def __init__(self, role_cfg: RoleCfg, max_tokens: int, client: Any = None):
        self.genai = require_sdk("google.genai", "gemini")
        self.types = self.genai.types
        self.model = role_cfg.model
        self.effort = role_cfg.effort
        self.options = role_cfg.provider_options.get(self.provider, {})
        self.max_tokens = max_tokens
        self.client = client if client is not None else self.genai.Client()

    def _contents(self, turns: list[Turn]) -> list:
        T = self.types
        contents = []
        for t in turns:
            role = "model" if t.role == "assistant" else "user"
            if t.role == "assistant" and t.provider == self.provider and t.native is not None:
                native = T.Content.model_validate(t.native)
                if native.parts:
                    contents.append(native)
                continue
            parts = []
            for b in t.blocks:
                if b["type"] == "text":
                    parts.append(T.Part(text=b["text"]))
                elif b["type"] == "tool_call":
                    parts.append(T.Part(function_call=T.FunctionCall(id=b["id"], name=b["name"], args=b["input"])))
                elif b["type"] == "tool_result":
                    key = "error" if b["is_error"] else "result"
                    parts.append(T.Part(function_response=T.FunctionResponse(
                        id=b["tool_call_id"], name=b["name"], response={key: b["content"]})))
            if not parts:
                continue  # the API rejects contents with no parts
            if contents and contents[-1].role == role and not (t.role == "assistant"):
                contents[-1] = T.Content(role=role, parts=list(contents[-1].parts) + parts)
            else:
                contents.append(T.Content(role=role, parts=parts))
        return contents

    def _config(self, system: str, **extra):
        T = self.types
        return T.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=self.max_tokens,
            thinking_config=T.ThinkingConfig(thinking_level=self.effort.upper()),
            **self.options, **extra,
        )

    def create(self, *, system: str, turns: list[Turn], tools: list[ToolSpec],
               memory_context: str | None = None) -> LLMResponse:
        T = self.types
        extra: dict[str, Any] = {"automatic_function_calling": T.AutomaticFunctionCallingConfig(disable=True)}
        if tools:
            extra["tools"] = [T.Tool(function_declarations=[
                T.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.input_schema)
                for t in tools])]
        instruction = f"{system}\n\n{memory_context}" if memory_context else system
        resp = self.client.models.generate_content(
            model=self.model, contents=self._contents(turns), config=self._config(instruction, **extra))
        return self._normalize(resp)

    def _normalize(self, resp: Any) -> LLMResponse:
        blocks: list[dict] = []
        native = None
        cand = resp.candidates[0] if resp.candidates else None
        if cand and cand.content:
            native = cand.content.model_dump(mode="json", exclude_none=True)
            for part in cand.content.parts or []:
                if part.function_call:
                    fc = part.function_call
                    blocks.append(tool_call_block(fc.id or f"call_{uuid.uuid4().hex[:8]}", fc.name, dict(fc.args or {})))
                elif part.text and not part.thought:
                    blocks.append(text_block(part.text))
        finish = getattr(cand.finish_reason, "name", str(cand.finish_reason)) if cand and cand.finish_reason else None
        blocked = resp.prompt_feedback is not None and resp.prompt_feedback.block_reason is not None
        if blocked or cand is None or finish in REFUSAL_REASONS:
            stop = "refusal"
        elif finish == "MALFORMED_FUNCTION_CALL":
            stop = "malformed"
        elif finish == "MAX_TOKENS":
            stop = "max_tokens"
        elif any(b["type"] == "tool_call" for b in blocks):
            stop = "tool_use"
        else:
            stop = "end_turn"
        m = resp.usage_metadata
        cached = (m.cached_content_token_count or 0) if m else 0
        usage = Usage(
            input_tokens=((m.prompt_token_count or 0) - cached) if m else 0,
            output_tokens=((m.candidates_token_count or 0) + (m.thoughts_token_count or 0)) if m else 0,
            cache_read_tokens=cached,
        )
        return LLMResponse(blocks=blocks, stop_reason=stop, usage=usage, model=self.model,
                           native=native, provider=self.provider)

    def parse(self, *, system: str, user: str, output_model):
        resp = self.client.models.generate_content(
            model=self.model, contents=user,
            config=self._config(system, response_mime_type="application/json", response_schema=output_model))
        if isinstance(resp.parsed, output_model):
            return resp.parsed
        if not resp.text:
            raise ValueError("Model returned no parsable output (refusal or truncation).")
        return output_model.model_validate_json(resp.text)
