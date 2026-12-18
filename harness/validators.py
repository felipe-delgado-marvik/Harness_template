"""Reusable validators. Artifact validators take a Path; response validators take the reply text.

verify_quotes is a cheap, deterministic anti-hallucination check: every quoted passage must
exist verbatim (whitespace-normalised) in the file it cites.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

ResponseValidator = Callable[[str], list[str]]

QUOTE = re.compile(r'["“]([^"”\n]{12,})["”]\s*\[source:\s*([^\]]+?)\s*\]')


def _norm(text: str) -> str:
    text = text.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    return " ".join(text.split())


def verify_quotes(text: str, sources_root: Path) -> list[str]:
    root = Path(sources_root).resolve()
    errors = []
    for quote, source in QUOTE.findall(text):
        target = (root / source).resolve()
        if root not in target.parents:
            errors.append(f"citation points outside the sources folder: {source}")
            continue
        if not target.is_file():
            errors.append(f"cited file does not exist: {source}")
            continue
        if _norm(quote) not in _norm(target.read_text()):
            errors.append(f'quote not found verbatim in {source}: "{quote[:80]}". Quote the source exactly or '
                          "paraphrase without quotation marks.")
    return errors


def quotes_verified(sources_root: Path) -> ResponseValidator:
    def quotes_verified(text: str) -> list[str]:
        return verify_quotes(text, sources_root)
    return quotes_verified
