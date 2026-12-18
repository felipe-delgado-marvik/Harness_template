from harness.config import HarnessConfig
from harness.context import ContextManager


def test_clip_short_unchanged(tmp_path):
    cm = ContextManager(HarnessConfig(tool_result_max_chars=10))
    assert cm.clip("short", tmp_path / "o.txt") == "short"
    assert not (tmp_path / "o.txt").exists()


def test_clip_writes_overflow_file(tmp_path):
    cm = ContextManager(HarnessConfig(tool_result_max_chars=10))
    out = cm.clip("x" * 25, tmp_path / "o" / "1.txt")
    assert out.startswith("x" * 10) and "truncated 15 chars" in out and str(tmp_path / "o" / "1.txt") in out
    assert (tmp_path / "o" / "1.txt").read_text() == "x" * 25


def test_memory_context_wrapped():
    cm = ContextManager(HarnessConfig())
    assert cm.memory_context("idx") == "<memory_index>\nidx\n</memory_index>"
    assert cm.memory_context("") is None


def test_memory_context_disabled():
    cfg = HarnessConfig()
    cfg.memory.inject_index = False
    assert ContextManager(cfg).memory_context("idx") is None


def test_system_text_joins_guidance():
    cm = ContextManager(HarnessConfig())
    assert cm.system_text("base", "guide") == "base\n\n<memory_guidance>\nguide\n</memory_guidance>"
    assert cm.system_text("base", None) == "base"
