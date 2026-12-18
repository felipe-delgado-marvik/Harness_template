"""Example project: write a cited research brief from the documents in workspace/sources.

To adapt the template, rewrite this package: tools, validators, prompt and deliverable.
The core only calls get_project(cfg).
"""
from __future__ import annotations

from pathlib import Path

from harness.config import HarnessConfig
from harness.project import Project, TaskSpec
from harness.validators import quotes_verified
from project.redact import redact
from project.tools import make_tools
from project.validators import make_validators

PROMPTS = Path(__file__).parent / "prompts"
PROMPT = PROMPTS / "system.md"
DELIVERABLE = "brief.md"


def get_project(cfg: HarnessConfig) -> Project:
    workspace, output = Path(cfg.paths.workspace), Path(cfg.paths.output)
    return Project(
        name="research-brief",
        system_prompt=PROMPT.read_text(),
        tools=make_tools(workspace, output),
        validators=make_validators(workspace),
        spec=TaskSpec(deliverable=output / DELIVERABLE, search_roots=[output]),
        # chat mode
        chat_system_prompt=(PROMPTS / "chat.md").read_text(),
        response_validators=[quotes_verified(workspace)],
        # memory: what dreaming may keep for each user, and a deterministic filter on every write
        memory_policy=(Path(__file__).parent / "memory_policy.md").read_text(),
        redact=redact,
    )
