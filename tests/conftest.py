from __future__ import annotations

import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"


@pytest.fixture
def scenario_copy(tmp_path: Path) -> Path:
    dest = tmp_path / "demo-bank-cv-screening"
    shutil.copytree(SCENARIO, dest)
    return dest
