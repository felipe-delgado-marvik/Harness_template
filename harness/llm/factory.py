"""Model factory. Add a provider by decorating a class with @register_provider("name")."""
from __future__ import annotations

from typing import Any, Callable

from harness.config import RoleCfg
from harness.llm.base import LLMClient

_REGISTRY: dict[str, Callable[..., LLMClient]] = {}


def register_provider(name: str):
    def deco(cls):
        _REGISTRY[name] = cls
        return cls
    return deco


def make_llm(role_cfg: RoleCfg, max_tokens: int, client: Any = None) -> LLMClient:
    try:
        cls = _REGISTRY[role_cfg.provider]
    except KeyError:
        raise ValueError(
            f"Unknown provider '{role_cfg.provider}'. Registered: {', '.join(sorted(_REGISTRY))}."
        ) from None
    return cls(role_cfg, max_tokens, client=client)


def require_sdk(module: str, extra: str):
    import importlib
    try:
        return importlib.import_module(module)
    except ImportError as e:
        raise ImportError(f"Provider needs '{module}'. Install it with: uv sync --extra {extra}") from e
