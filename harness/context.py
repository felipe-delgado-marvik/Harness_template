"""Context management that keeps history append-only.

Large tool output is clipped *before* it enters history (full text saved to
disk); earlier turns are never edited, which preserved-thinking models require.
"""
from __future__ import annotations

import re
from pathlib import Path

from harness.config import HarnessConfig


class ContextManager:
    def __init__(self, cfg: HarnessConfig):
        self.cfg = cfg

    def system_text(self, base_prompt: str, memory_guidance: str | None) -> str:
        if not memory_guidance:
            return base_prompt
        return f"{base_prompt}\n\n<memory_guidance>\n{memory_guidance}\n</memory_guidance>"

    def memory_context(self, index: str | None) -> str | None:
        if not index or not self.cfg.memory.inject_index:
            return None
        safe = re.sub(r"</\s*memory_index\s*>", "&lt;/memory_index&gt;", index, flags=re.IGNORECASE)
        return f"<memory_index>\n{safe}\n</memory_index>"

    def clip(self, text: str, overflow_path: Path) -> str:
        limit = self.cfg.tool_result_max_chars
        if len(text) <= limit:
            return text
        overflow_path.parent.mkdir(parents=True, exist_ok=True)
        overflow_path.write_text(text)
        return f"{text[:limit]}\n[truncated {len(text) - limit} chars; full output at {overflow_path}]"
