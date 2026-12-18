"""Scripted, provider-neutral fake LLM for loop/dreaming/eval tests."""
import copy

from harness.llm.base import LLMResponse, Usage, text_block, tool_call_block

__all__ = ["FakeLLM", "reply", "call", "text_block", "tool_call_block"]


def reply(text="done", stop="end_turn"):
    return LLMResponse([text_block(text)], stop, Usage(input_tokens=100, output_tokens=10), "fake", provider="fake")


def call(*calls, text=None):
    blocks = ([text_block(text)] if text else []) + [tool_call_block(f"c{i}-{name}", name, inp) for i, (name, inp) in enumerate(calls)]
    return LLMResponse(blocks, "tool_use", Usage(input_tokens=100, output_tokens=10), "fake", provider="fake")


class FakeLLM:
    provider = "fake"
    model = "fake"

    def __init__(self, script=None, parsed=None, default=None):
        self.script = list(script or [])
        self.parsed = list(parsed or [])
        self.default = default
        self.calls = []
        self.parse_calls = []

    def create(self, *, system, turns, tools, memory_context=None):
        self.calls.append({"system": system, "turns": copy.deepcopy([t.to_dict() for t in turns]),
                           "tools": [t.name for t in tools], "memory_context": memory_context})
        if self.script:
            return self.script.pop(0)
        if self.default is not None:
            return self.default
        raise AssertionError("FakeLLM script exhausted")

    def parse(self, *, system, user, output_model):
        self.parse_calls.append({"system": system, "user": user})
        return self.parsed.pop(0)
