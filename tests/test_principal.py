import pytest

from harness.config import HarnessConfig
from harness.principal import Principal, discover_principals, scoped


@pytest.mark.parametrize("bad", ["", "..", "a/b", "Alice", "a b", "-x", "x" * 65, "a.b"])
def test_rejects_bad_ids(bad):
    with pytest.raises(ValueError):
        Principal(org="acme", user=bad)
    with pytest.raises(ValueError):
        Principal(org=bad, user="alice")


def test_default_principal():
    p = Principal()
    assert (p.org, p.user) == ("default", "default")


def test_scoped_formats_template():
    assert str(scoped("memory_store/{org}/users/{user}", Principal("acme", "alice"))) == "memory_store/acme/users/alice"


def test_scoped_without_placeholders_passes_through():
    assert str(scoped("/tmp/x/runs", Principal("acme", "alice"))) == "/tmp/x/runs"


def test_discover_principals(tmp_path):
    for org, user in [("acme", "alice"), ("acme", "bob"), ("beta", "carol"), ("acme", "Bad Name")]:
        (tmp_path / "runs" / org / user).mkdir(parents=True)
    found = discover_principals(str(tmp_path / "runs/{org}/{user}"))
    assert found == [Principal("acme", "alice"), Principal("acme", "bob"), Principal("beta", "carol")]


def test_discover_without_placeholders_returns_default(tmp_path):
    assert discover_principals(str(tmp_path / "runs")) == [Principal()]


def test_config_defaults_are_templates():
    cfg = HarnessConfig()
    assert cfg.memory.path == "memory_store/{org}/users/{user}"
    assert cfg.memory.shared_paths == ["memory_store/{org}/shared"]
    assert cfg.paths.runs == "runs/{org}/{user}"
    assert cfg.sessions.path == "sessions/{org}/{user}"
