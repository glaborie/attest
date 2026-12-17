from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from attest.evaluate import evaluate
from attest.evidence import Bundle
from attest.models import Status

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"
MUTATIONS: list[dict[str, Any]] = yaml.safe_load(
    (ROOT / "golden" / "mutations.yaml").read_text(encoding="utf-8")
)["mutations"]


def apply_mutation(root: Path, mutation: dict[str, Any]) -> None:
    if "set" in mutation:
        spec = mutation["set"]
        path = root / spec["file"]
        data = json.loads(path.read_text(encoding="utf-8"))
        parts = spec["path"].split(".")
        cursor = data
        for part in parts[:-1]:
            cursor = cursor[part]
        cursor[parts[-1]] = spec["value"]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    elif "append" in mutation:
        spec = mutation["append"]
        path = root / spec["file"]
        path.write_text(path.read_text(encoding="utf-8") + spec["text"], encoding="utf-8")
    elif "delete" in mutation:
        (root / mutation["delete"]).unlink()
    else:
        raise ValueError(f"unknown mutation operation: {mutation}")


@pytest.mark.parametrize("mutation", MUTATIONS, ids=[m["name"] for m in MUTATIONS])
def test_mutation_produces_expected_status(tmp_path: Path, mutation: dict[str, Any]) -> None:
    dest = tmp_path / "scenario"
    shutil.copytree(SCENARIO, dest)
    apply_mutation(dest, mutation)
    pack = evaluate(Bundle.load(dest), ROOT / "rules", generated_at="2028-01-15T12:00:00Z")
    finding = {f.rule_id: f for f in pack.findings}[mutation["rule_id"]]
    assert finding.status == Status(mutation["expect"]), (
        mutation["name"],
        finding.status,
        finding.reason,
    )


def test_mutations_have_unique_names() -> None:
    names = [m["name"] for m in MUTATIONS]
    assert len(names) == len(set(names)) == 17
