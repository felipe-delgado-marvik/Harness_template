import pytest

from harness.config import RoleCfg
from harness.llm import make_llm, register_provider
from harness.llm.base import Usage
from harness.llm.cost import estimate_cost
from harness.config import PriceCfg


def test_make_llm_each_provider():
    for provider in ("anthropic", "openai", "gemini"):
        llm = make_llm(RoleCfg(provider=provider, model="m"), 1000, client=object())
        assert llm.provider == provider and llm.model == "m"


def test_unknown_provider_lists_registered():
    with pytest.raises(ValueError, match="anthropic"):
        make_llm(RoleCfg(provider="nope", model="m"), 1000)


def test_register_custom_provider():
    @register_provider("custom-test")
    class Custom:
        def __init__(self, role_cfg, max_tokens, client=None):
            self.provider, self.model = "custom-test", role_cfg.model

    assert make_llm(RoleCfg(provider="custom-test", model="x"), 10).model == "x"


def test_cost_estimate():
    prices = {"claude-opus-5-5": PriceCfg(input=4.0, output=20.0)}
    assert estimate_cost(Usage(input_tokens=1_000_000), "claude-opus-5-5", prices) == pytest.approx(4.0)
    assert estimate_cost(Usage(output_tokens=1_000_000), "unknown", prices) == 0.0
