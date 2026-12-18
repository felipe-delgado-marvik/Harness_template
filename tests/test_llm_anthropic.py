from pydantic import BaseModel

from harness.config import RoleCfg
from harness.llm.anthropic_provider import AnthropicLLM
from harness.llm.base import ToolSpec, Turn, text_block, tool_call_block, tool_result_block
from tests.llm_fakes import Obj, anthropic_client, anthropic_response

TOOLS = [ToolSpec("echo", "Echo.", {"type": "object", "properties": {}, "required": [], "additionalProperties": False})]


def _llm(model="claude-opus-5-5", response=None, parsed=None, **opts):
    response = response or anthropic_response([Obj(type="text", text="ok")])
    client, plain, beta, parse = anthropic_client(response, parsed)
    llm = AnthropicLLM(RoleCfg(model=model, effort="high", provider_options={"anthropic": opts}), 16000, client=client)
    return llm, plain, beta, parse


def _create(llm, turns=None, memory=None):
    return llm.create(system="sys", turns=turns or [Turn("user", [text_block("hi")])], tools=TOOLS, memory_context=memory)


def test_opus_uses_beta_with_fallbacks():
    llm, plain, beta, _ = _llm()
    _create(llm)
    assert not plain.calls
    kw = beta.calls[0]
    assert kw["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in kw["betas"]


def test_haiku_plain_endpoint_no_fallbacks():
    llm, plain, beta, _ = _llm(model="claude-haiku-5-5")
    _create(llm)
    assert not beta.calls and "fallbacks" not in plain.calls[0]


def test_effort_explicit_no_temperature_no_tool_choice():
    llm, _, beta, _ = _llm()
    _create(llm)
    kw = beta.calls[0]
    assert kw["output_config"] == {"effort": "high"}
    assert "temperature" not in kw and "tool_choice" not in kw
    assert kw["tools"][0]["strict"] is True


def test_context_editing_betas_merged():
    llm, _, beta, _ = _llm(context_editing=True)
    _create(llm)
    kw = beta.calls[0]
    assert set(kw["betas"]) == {"server-side-fallback-2026-07-01", "context-management-2025-06-27"}
    assert kw["context_management"]["edits"][0]["type"] == "clear_tool_uses_20250919"


def test_system_cache_control_on_last_block_and_memory():
    llm, _, beta, _ = _llm()
    _create(llm, memory="<memory_index>x</memory_index>")
    system = beta.calls[0]["system"]
    assert [b["text"] for b in system] == ["sys", "<memory_index>x</memory_index>"]
    assert "cache_control" in system[-1] and "cache_control" not in system[0]


def test_tool_call_roundtrip_neutral():
    resp = anthropic_response([Obj(type="thinking", thinking="", signature="s"),
                               Obj(type="tool_use", id="t1", name="echo", input={"a": 1})], stop_reason="tool_use")
    llm, _, _, _ = _llm(response=resp)
    out = _create(llm)
    assert out.stop_reason == "tool_use"
    assert out.blocks == [tool_call_block("t1", "echo", {"a": 1})]
    assert out.native[0]["type"] == "thinking"
    assert out.usage.input_tokens == 10


def test_native_replayed_same_provider_and_results_translated():
    llm, _, beta, _ = _llm()
    native = [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "tool_use", "id": "t1", "name": "echo", "input": {}}]
    turns = [Turn("user", [text_block("hi")]),
             Turn("assistant", [tool_call_block("t1", "echo", {})], native=native, provider="anthropic"),
             Turn("user", [tool_result_block("t1", "echo", "out", is_error=True)])]
    _create(llm, turns)
    msgs = beta.calls[0]["messages"]
    assert msgs[1] == {"role": "assistant", "content": native}
    assert msgs[2]["content"][0] == {"type": "tool_result", "tool_use_id": "t1", "content": "out", "is_error": True}


def test_neutral_rebuild_when_native_from_other_provider():
    llm, _, beta, _ = _llm()
    turns = [Turn("user", [text_block("hi")]),
             Turn("assistant", [text_block("a"), tool_call_block("c1", "echo", {"x": 1})], native=[{"x": 1}], provider="openai"),
             Turn("user", [tool_result_block("c1", "echo", "r")])]
    _create(llm, turns)
    assert beta.calls[0]["messages"][1]["content"] == [
        {"type": "text", "text": "a"}, {"type": "tool_use", "id": "c1", "name": "echo", "input": {"x": 1}}]


def test_refusal_and_pause_normalized():
    for raw, norm in [("refusal", "refusal"), ("pause_turn", "pause"), ("max_tokens", "max_tokens"), ("stop_sequence", "end_turn")]:
        llm, _, _, _ = _llm(response=anthropic_response([], stop_reason=raw))
        assert _create(llm).stop_reason == norm


class Verdict(BaseModel):
    ok: bool


def test_parse_returns_model():
    llm, _, _, parse = _llm(model="claude-haiku-5-5", parsed=Verdict(ok=True))
    assert llm.parse(system="s", user="u", output_model=Verdict) == Verdict(ok=True)
    assert parse.calls[0]["output_format"] is Verdict
