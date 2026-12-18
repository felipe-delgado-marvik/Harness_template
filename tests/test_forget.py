import json

from harness.config import HarnessConfig
from harness.lifecycle import forget
from harness.principal import Principal

A, B = Principal("acme", "alice"), Principal("acme", "bob")


def _cfg(tmp_path):
    cfg = HarnessConfig()
    cfg.paths.runs = str(tmp_path / "runs/{org}/{user}")
    cfg.memory.path = str(tmp_path / "mem/{org}/users/{user}")
    cfg.memory.shared_paths = [str(tmp_path / "mem/{org}/shared")]
    cfg.sessions.path = str(tmp_path / "sessions/{org}/{user}")
    for root in ("runs/acme/{u}/run-1", "mem/acme/users/{u}/.versions", "sessions/acme/{u}"):
        for u in ("alice", "bob"):
            (tmp_path / root.format(u=u)).mkdir(parents=True)
            (tmp_path / root.format(u=u) / "f.md").write_text("x")
    (tmp_path / "mem/acme/shared").mkdir(parents=True)
    (tmp_path / "mem/acme/shared/_index.md").write_text("firm")
    return cfg


def test_dry_run_deletes_nothing(tmp_path):
    cfg = _cfg(tmp_path)
    paths = forget(cfg, A, dry_run=True)
    assert len(paths) == 3 and all(p.exists() for p in paths)


def test_only_target_principal_deleted(tmp_path):
    cfg = _cfg(tmp_path)
    deleted = forget(cfg, A, dry_run=False)
    assert {p.name for p in deleted} == {"alice"}
    assert not (tmp_path / "mem/acme/users/alice").exists()
    assert not (tmp_path / "runs/acme/alice").exists() and not (tmp_path / "sessions/acme/alice").exists()
    assert (tmp_path / "mem/acme/users/bob").exists()
    assert (tmp_path / "runs/acme/bob").exists() and (tmp_path / "mem/acme/shared/_index.md").exists()


def test_refuses_unscoped_paths(tmp_path):
    cfg = _cfg(tmp_path)
    cfg.paths.runs = str(tmp_path / "runs")  # shared by everyone: must not be deleted
    deleted = forget(cfg, A, dry_run=False)
    assert (tmp_path / "runs").exists() and all("runs" not in str(p) for p in deleted)
