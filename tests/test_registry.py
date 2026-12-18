from pydantic import BaseModel

from harness.tools.registry import Tool, ToolRegistry, strict_schema


class Inner(BaseModel):
    a: int
    b: str | None = None


class Outer(BaseModel):
    inner: Inner
    items: list[Inner]
    note: str | None = None


def _walk_objects(schema):
    if isinstance(schema, dict):
        if schema.get("type") == "object":
            yield schema
        for v in schema.values():
            yield from _walk_objects(v)
    elif isinstance(schema, list):
        for v in schema:
            yield from _walk_objects(v)


def test_schema_is_strict():
    s = strict_schema(Outer)
    assert "$defs" not in s and "$ref" not in str(s)
    objs = list(_walk_objects(s))
    assert len(objs) >= 3
    for o in objs:
        assert o["additionalProperties"] is False
        assert set(o["required"]) == set(o["properties"])


class EchoIn(BaseModel):
    text: str


def _registry(fn=lambda i: i.text):
    return ToolRegistry([Tool("echo", "Echo text back.", EchoIn, fn), Tool("alpha", "A.", EchoIn, fn)])


def test_schemas_sorted_and_strict():
    schemas = _registry().schemas()
    assert [s["name"] for s in schemas] == ["alpha", "echo"]
    assert schemas[0]["input_schema"]["additionalProperties"] is False


def test_execute_ok():
    r = _registry().execute("echo", {"text": "hi"})
    assert r.content == "hi" and not r.is_error


def test_execute_unknown_tool_is_error():
    r = _registry().execute("nope", {})
    assert r.is_error and "alpha" in r.content


def test_execute_validation_error_is_error():
    r = _registry().execute("echo", {"txt": "hi"})
    assert r.is_error and "text" in r.content


def test_execute_exception_is_error():
    def boom(_):
        raise RuntimeError("disk full")

    r = _registry(boom).execute("echo", {"text": "x"})
    assert r.is_error and "disk full" in r.content


def test_execute_repairs_string_input():
    r = _registry().execute("echo", '```json\n{"text": "hi",}\n```')
    assert r.content == "hi" and not r.is_error
