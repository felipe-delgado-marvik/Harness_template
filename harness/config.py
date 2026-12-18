"""Typed configuration loaded from config/harness.yaml.

Every mechanism in the harness can be switched off here, so a candidate harness
never carries modules that do not earn their cost.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Effort = Literal["low", "medium", "high"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoleCfg(_Strict):
    """Which provider/model plays a role (agent, worker, judge)."""

    provider: str = "anthropic"
    model: str = "claude-opus-5-5"
    effort: Effort = "high"
    provider_options: dict[str, dict[str, Any]] = Field(default_factory=dict)  # {provider: {option: value}}


def _worker() -> RoleCfg:
    return RoleCfg(model="claude-haiku-5-5", effort="low")


class ModelsCfg(_Strict):
    agent: RoleCfg = Field(default_factory=RoleCfg)
    worker: RoleCfg = Field(default_factory=_worker)
    judge: RoleCfg = Field(default_factory=_worker)


class GatesCfg(_Strict):
    landing: bool = True
    validation: bool = True
    max_feedback_rounds: int = 2


class MemoryCfg(_Strict):
    enabled: bool = True
    path: str = "memory_store/{org}/users/{user}"          # personal store; only dreaming writes it
    shared_paths: list[str] = Field(default_factory=lambda: ["memory_store/{org}/shared"])  # always read-only
    access: Literal["read_only", "read_write"] = "read_only"
    inject_index: bool = True


class PathsCfg(_Strict):
    workspace: str = "workspace"
    output: str = "output/{org}/{user}"
    runs: str = "runs/{org}/{user}"


class SessionsCfg(_Strict):
    path: str = "sessions/{org}/{user}"


class PriceCfg(_Strict):
    input: float
    output: float


class HarnessConfig(_Strict):
    project_module: str = "project"
    models: ModelsCfg = Field(default_factory=ModelsCfg)
    max_tokens: int = 16000
    max_turns: int = 40
    tool_result_max_chars: int = 20000
    loop_repeat_limit: int = 3
    gates: GatesCfg = Field(default_factory=GatesCfg)
    memory: MemoryCfg = Field(default_factory=MemoryCfg)
    paths: PathsCfg = Field(default_factory=PathsCfg)
    sessions: SessionsCfg = Field(default_factory=SessionsCfg)
    prices: dict[str, PriceCfg] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _per_user_paths_are_scoped(self) -> "HarnessConfig":
        """If runs are per user, everything else a user owns must be too, or users silently share it."""
        if "{user}" in self.paths.runs:
            unscoped = [name for name, value in (("memory.path", self.memory.path),
                                                 ("sessions.path", self.sessions.path),
                                                 ("paths.output", self.paths.output)) if "{user}" not in value]
            if unscoped:
                raise ValueError(f"{', '.join(unscoped)} must contain {{user}} when paths.runs does; "
                                 "otherwise different users share it.")
        return self


def load_config(path: str | Path = "config/harness.yaml") -> HarnessConfig:
    data = yaml.safe_load(Path(path).read_text()) or {}
    return HarnessConfig.model_validate(data)
