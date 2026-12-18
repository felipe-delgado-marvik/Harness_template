from types import SimpleNamespace

from google.genai import types
from pydantic import BaseModel

from harness.config import RoleCfg
from harness.llm.base import ToolSpec, Turn, text_block, tool_call_block, tool_result_block
from harness.llm.gemini_provider import GeminiLLM
from tests.llm_fakes import Recorder

SCHEMA = {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"], "additionalProperties": False}
TOOLS = [ToolSpec("echo", "Echo.", SCHEMA)]


def _resp(parts, finish="STOP", block=None, parsed=None, text=None):
    cand = types.Candidate(content=types.Content(role="model", parts=parts), finish_reason=finish) if parts is not None else None
    return types.GenerateContentResponse(
        candidates=[cand] if cand else [],
        prompt_feedback=types.GenerateContentResponsePromptFeedback(block_reason=block) if block else None,
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=100, cached_content_token_count=30, candidates_token_count=5, thoughts_token_count=20),
    )


def _llm(response):
    gen = Recorder(response)
    client = SimpleNamespace(models=SimpleNamespace(generate_content=gen))
    return GeminiLLM(RoleCfg(provider="gemini", model="gemini-x", effort="high"), 16000, client=client), gen


def test_tools_translated_and_config():
    llm, gen = _llm(_resp([types.Part(text="hi")]))
    llm.create(system="sys", turns=[Turn("user", [text_block("q")])], tools=TOOLS, memory_context="MEM")
    kw = gen.calls[0]
    cfg = kw["config"]
    decl = cfg.tools[0].function_declarations[0]
    assert decl.name == "echo" and decl.parameters_json_schema == SCHEMA
    assert cfg.system_instruction == "sys\n\nMEM"
    assert cfg.thinking_config.thinking_level == types.ThinkingLevel.HIGH
    assert cfg.automatic_function_calling.disable is True
    assert cfg.max_output_tokens == 16000
    assert kw["contents"][0].role == "user" and kw["contents"][0].parts[0].text == "q"


def test_tool_call_parsed_to_neutral_and_native_json():
    parts = [types.Part(text="plan", thought=True, thought_signature=b"sig"),
             types.Part(function_call=types.FunctionCall(id="f1", name="echo", args={"a": 1}))]
    llm, _ = _llm(_resp(parts))
    out = llm.create(system="s", turns=[Turn("user", [text_block("q")])], tools=TOOLS)
    assert out.stop_reason == "tool_use"
    assert out.blocks == [tool_call_block("f1", "echo", {"a": 1})]
    assert isinstance(out.native, dict) and out.native["role"] == "model"


def test_missing_call_id_generated():
    llm, _ = _llm(_resp([types.Part(function_call=types.FunctionCall(name="echo", args={"a": 1}))]))
    out = llm.create(system="s", turns=[Turn("user", [text_block("q")])], tools=TOOLS)
    assert out.blocks[0]["id"]


def test_native_replayed_and_tool_result_translated():
    native = types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(id="f1", name="echo", args={"a": 1}), thought_signature=b"sig")]).model_dump(mode="json", exclude_none=True)
    llm, gen = _llm(_resp([types.Part(text="done")]))
    turns = [Turn("user", [text_block("q")]),
             Turn("assistant", [tool_call_block("f1", "echo", {"a": 1})], native=native, provider="gemini"),
             Turn("user", [tool_result_block("f1", "echo", "out", is_error=True)])]
    llm.create(system="s", turns=turns, tools=TOOLS)
    contents = gen.calls[0]["contents"]
    assert contents[1].parts[0].thought_signature == b"sig"
    fr = contents[2].parts[0].function_response
    assert fr.name == "echo" and fr.id == "f1" and fr.response == {"error": "out"}


def test_neutral_rebuild_from_other_provider():
    llm, gen = _llm(_resp([types.Part(text="done")]))
    turns = [Turn("user", [text_block("q")]),
             Turn("assistant", [text_block("a"), tool_call_block("t1", "echo", {"a": 2})], native=[{}], provider="anthropic"),
             Turn("user", [tool_result_block("t1", "echo", "r")])]
    llm.create(system="s", turns=turns, tools=TOOLS)
    c = gen.calls[0]["contents"][1]
    assert c.role == "model" and c.parts[0].text == "a" and c.parts[1].function_call.args == {"a": 2}


def test_stop_reason_normalized():
    cases = [(_resp([types.Part(text="x")]), "end_turn"),
             (_resp([types.Part(text="x")], finish="MAX_TOKENS"), "max_tokens"),
             (_resp([types.Part(text="x")], finish="SAFETY"), "refusal"),
             (_resp(None, block="SAFETY"), "refusal")]
    for resp, expected in cases:
        llm, _ = _llm(resp)
        assert llm.create(system="s", turns=[Turn("user", [text_block("q")])], tools=[]).stop_reason == expected


def test_usage_normalized():
    llm, _ = _llm(_resp([types.Part(text="x")]))
    u = llm.create(system="s", turns=[Turn("user", [text_block("q")])], tools=[]).usage
    assert (u.input_tokens, u.cache_read_tokens, u.output_tokens) == (70, 30, 25)


class V(BaseModel):
    ok: bool


def test_parse_returns_model():
    resp = _resp([types.Part(text='{"ok": true}')])
    llm, gen = _llm(resp)
    assert llm.parse(system="s", user="u", output_model=V) == V(ok=True)
    assert gen.calls[0]["config"].response_schema is V
