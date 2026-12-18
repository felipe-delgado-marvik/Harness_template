"""The contract between the generic core and a concrete project.

A project module (named by `project_module` in config) exposes
`get_project(cfg: HarnessConfig) -> Project`. That is the only coupling.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from pathlib import Path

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
    validators: list[Validator]
    spec: TaskSpec


def load_project(cfg: HarnessConfig) -> Project:
    module = importlib.import_module(cfg.project_module)
    return module.get_project(cfg)
