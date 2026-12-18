import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path, monkeypatch):
    """Relative default paths (memory_store/, runs/, sessions/) must never land in the repo during tests."""
    monkeypatch.chdir(tmp_path)
    yield
