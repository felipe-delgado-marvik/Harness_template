from tests.conftest import REPO
import pytest
from pydantic import ValidationError

from harness.config import load_config


def _write(tmp_path, text):
    p = tmp_path / "harness.yaml"
    p.write_text(text)
    return p


def test_load_defaults(tmp_path):
    cfg = load_config(_write(tmp_path, "project_module: project\n"))
    assert cfg.max_turns == 40
    assert cfg.memory.access == "read_only"
    assert cfg.models.agent.provider == "anthropic"
    assert cfg.models.agent.model == "claude-opus-5-5"
    assert cfg.models.worker.model == "claude-haiku-5-5"


def test_role_override(tmp_path):
    cfg = load_config(_write(tmp_path, "models:\n  agent:\n    provider: openai\n    model: gpt-x\n    effort: medium\n"))
    assert cfg.models.agent.provider == "openai"
    assert cfg.models.agent.effort == "medium"
    assert cfg.models.judge.provider == "anthropic"


def test_unknown_key_rejected(tmp_path):
    with pytest.raises(ValidationError):
        load_config(_write(tmp_path, "max_turnz: 3\n"))


def test_repo_config_loads():
    cfg = load_config(REPO / "config/harness.yaml")
    assert cfg.project_module == "project"
