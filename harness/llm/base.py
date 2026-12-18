"""Provider-neutral types. The loop, dreaming and evals only ever see these.

Each assistant turn keeps two views:
- `blocks`: neutral text / tool_call blocks any provider can rebuild from;
- `native`: the provider's raw payload (thinking signatures, reasoning items,
  thought signatures). It is replayed verbatim to the same provider so history
  stays append-only and no reasoning is lost.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel

StopReason = Literal["end_turn", "tool_use", "max_tokens", "refusal", "pause", "malformed", "context_full"]


def text_block(text: str) -> dict:
    return {"type": "text", "text": text}


def tool_call_block(id: str, name: str, input: Any) -> dict:
    return {"type": "tool_call", "id": id, "name": name, "input": input}


def tool_result_block(tool_call_id: str, name: str, content: str, is_error: bool = False) -> dict:
    return {"type": "tool_result", "tool_call_id": tool_call_id, "name": name, "content": content, "is_error": is_error}


@dataclass
class Usage:
    input_tokens: int = 0          # uncached input
    output_tokens: int = 0         # includes reasoning/thinking tokens
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def add(self, other: "Usage") -> None:
        for k, v in asdict(other).items():
            setattr(self, k, getattr(self, k) + v)


@dataclass
class Turn:
    role: Literal["user", "assistant"]
    blocks: list[dict]
    native: Any = None
    provider: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict


@dataclass
class LLMResponse:
    blocks: list[dict]
    stop_reason: StopReason
    usage: Usage = field(default_factory=Usage)
    model: str = ""
    native: Any = None
    provider: str | None = None

    def turn(self) -> Turn:
        return Turn("assistant", self.blocks, native=self.native, provider=self.provider)

    @property
    def tool_calls(self) -> list[dict]:
        return [b for b in self.blocks if b["type"] == "tool_call"]


@runtime_checkable
class LLMClient(Protocol):
    provider: str
    model: str

    def create(self, *, system: str, turns: list[Turn], tools: list[ToolSpec],
               memory_context: str | None = None) -> LLMResponse: ...

    def parse(self, *, system: str, user: str, output_model: type[BaseModel]) -> BaseModel: ...
