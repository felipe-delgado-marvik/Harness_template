"""The contract between the generic core and a concrete project.

A project module (named by `project_module` in config) exposes
`get_project(cfg: HarnessConfig) -> Project`. That is the only coupling.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from harness.config import HarnessConfig
from harness.gates import Validator
from harness.tools import Tool


@dataclass
class TaskSpec:
    deliverable: Path | None
    search_roots: list[Path] = field(default_factory=list)


@dataclass
class Project:
    name: str
    system_prompt: str
    tools: list[Tool]
    validators: list[Validator]                     # artifact validators: Path -> errors
    spec: TaskSpec
    response_validators: list[Callable[[str], list[str]]] = field(default_factory=list)  # reply text -> errors
    chat_system_prompt: str | None = None           # chat mode prompt; falls back to system_prompt
    memory_policy: str | None = None                # what dreaming may / must not store for this domain
    redact: Callable[[str], str] | None = None      # deterministic filter on every dreaming memory write


def load_project(cfg: HarnessConfig) -> Project:
    module = importlib.import_module(cfg.project_module)
    return module.get_project(cfg)
