import json

import pytest
from pydantic import BaseModel

from harness.config import RoleCfg
from harness.llm.base import ToolSpec, Turn, text_block, tool_call_block, tool_result_block
from harness.llm.openai_provider import OpenAILLM
from tests.llm_fakes import Obj, Recorder

SCHEMA = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
TOOLS = [ToolSpec("echo", "Echo.", SCHEMA)]


def _resp(output, status="completed", reason=None, cached=0):
    return Obj(output=output, status=status,
               incomplete_details=Obj(reason=reason) if reason else None,
               usage=Obj(input_tokens=100, output_tokens=7, input_tokens_details=Obj(cached_tokens=cached)),
               model="gpt-x")


def _llm(response, parsed=None):
    create, parse = Recorder(response), Recorder(Obj(output_parsed=parsed))
    from types import SimpleNamespace
    client = SimpleNamespace(responses=SimpleNamespace(create=create, parse=parse))
    return OpenAILLM(RoleCfg(provider="openai", model="gpt-x", effort="medium"), 16000, client=client), create, parse


def _msg(text):
    return Obj(type="message", role="assistant", content=[Obj(type="output_text", text=text)])


def test_tools_translated_and_request_shape():
    llm, create, _ = _llm(_resp([_msg("hi")]))
    llm.create(system="sys", turns=[Turn("user", [text_block("q")])], tools=TOOLS, memory_context="MEM")
    kw = create.calls[0]
    assert kw["tools"] == [{"type": "function", "name": "echo", "description": "Echo.", "parameters": SCHEMA, "strict": True}]
    assert kw["instructions"] == "sys\n\nMEM"
    assert kw["reasoning"] == {"effort": "medium"} and kw["store"] is False
    assert kw["max_output_tokens"] == 16000
    assert kw["input"] == [{"role": "user", "content": "q"}]


def test_tool_call_parsed_to_neutral():
    fc = Obj(type="function_call", id="fc_1", call_id="call_1", name="echo", arguments='{"a": 1}')
    llm, _, _ = _llm(_resp([Obj(type="reasoning", id="r1", summary=[]), fc]))
    out = llm.create(system="s", turns=[Turn("user", [text_block("q")])], tools=TOOLS)
    assert out.stop_reason == "tool_use"
    assert out.blocks == [tool_call_block("call_1", "echo", {"a": 1})]
    assert [i["type"] for i in out.native] == ["reasoning", "function_call"]


def test_tool_result_translated_and_native_replayed():
    llm, create, _ = _llm(_resp([_msg("done")]))
    native = [{"type": "reasoning", "id": "r1"}, {"type": "function_call", "call_id": "call_1", "name": "echo", "arguments": "{}"}]
    turns = [Turn("user", [text_block("q")]),
             Turn("assistant", [tool_call_block("call_1", "echo", {})], native=native, provider="openai"),
             Turn("user", [tool_result_block("call_1", "echo", "out"), text_block("note")])]
    llm.create(system="s", turns=turns, tools=TOOLS)
    inp = create.calls[0]["input"]
    assert inp[1:3] == native
    assert inp[3] == {"type": "function_call_output", "call_id": "call_1", "output": "out"}
    assert inp[4] == {"role": "user", "content": "note"}


def test_neutral_rebuild_from_other_provider():
    llm, create, _ = _llm(_resp([_msg("done")]))
    turns = [Turn("user", [text_block("q")]),
             Turn("assistant", [text_block("thinking aloud"), tool_call_block("t1", "echo", {"x": 1})], native=[{}], provider="anthropic"),
             Turn("user", [tool_result_block("t1", "echo", "r")])]
    llm.create(system="s", turns=turns, tools=TOOLS)
    inp = create.calls[0]["input"]
    assert inp[1] == {"role": "assistant", "content": "thinking aloud"}
    assert inp[2] == {"type": "function_call", "call_id": "t1", "name": "echo", "arguments": json.dumps({"x": 1})}


def test_stop_reason_normalized():
    cases = [(_resp([_msg("x")]), "end_turn"),
             (_resp([_msg("x")], status="incomplete", reason="max_output_tokens"), "max_tokens"),
             (_resp([], status="incomplete", reason="content_filter"), "refusal"),
             (_resp([Obj(type="message", role="assistant", content=[Obj(type="refusal", refusal="no")])]), "refusal")]
    for resp, expected in cases:
        llm, _, _ = _llm(resp)
        assert llm.create(system="s", turns=[Turn("user", [text_block("q")])], tools=[]).stop_reason == expected


def test_usage_normalized():
    llm, _, _ = _llm(_resp([_msg("x")], cached=40))
    u = llm.create(system="s", turns=[Turn("user", [text_block("q")])], tools=[]).usage
    assert (u.input_tokens, u.cache_read_tokens, u.output_tokens) == (60, 40, 7)


class V(BaseModel):
    ok: bool


def test_parse_returns_model():
    llm, _, parse = _llm(None, parsed=V(ok=True))
    assert llm.parse(system="s", user="u", output_model=V) == V(ok=True)
    assert parse.calls[0]["text_format"] is V


def test_parse_refusal_raises():
    llm, _, _ = _llm(None, parsed=None)
    with pytest.raises(ValueError):
        llm.parse(system="s", user="u", output_model=V)
