from harness.tools.repair import LoopDetector, coerce_input


def test_coerce_dict_passthrough():
    assert coerce_input({"a": 1}) == {"a": 1}


def test_coerce_fenced_json():
    assert coerce_input('```json\n{"a": 1}\n```') == {"a": 1}


def test_coerce_trailing_comma():
    assert coerce_input('{"a": [1, 2,], }') == {"a": [1, 2]}


def test_coerce_unclosed_brace():
    assert coerce_input('{"a": {"b": [1, 2') == {"a": {"b": [1, 2]}}


def test_coerce_garbage_returns_none():
    assert coerce_input("not json at all") is None
    assert coerce_input(42) is None


def test_loop_detector_counts_consecutive_identical():
    d = LoopDetector(limit=3)
    assert [d.record("a", {"x": 1}) for _ in range(3)] == [1, 2, 3]
    d2 = LoopDetector(limit=3)
    assert [d2.record("a", {"x": 1}), d2.record("b", {}), d2.record("a", {"x": 1})] == [1, 1, 1]


def test_loop_detector_key_order_insensitive():
    d = LoopDetector(limit=3)
    d.record("a", {"x": 1, "y": 2})
    assert d.record("a", {"y": 2, "x": 1}) == 2
