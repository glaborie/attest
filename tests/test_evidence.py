from __future__ import annotations

import shutil
from pathlib import Path

from attest.evidence import Bundle

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"


def test_manifest_documents_verify() -> None:
    bundle = Bundle.load(SCENARIO)
    assert len(bundle.manifest) == 21
    assert all(check.attested for check in bundle.doc_checks.values())


def test_tampered_document_fails_verification(tmp_path: Path) -> None:
    dest = tmp_path / "scenario"
    shutil.copytree(SCENARIO, dest)
    target = dest / "docs" / "qms-manual.md"
    target.write_text(target.read_text(encoding="utf-8") + "\nTampered.\n", encoding="utf-8")
    bundle = Bundle.load(dest)
    assert bundle.is_attested("docs/qms-manual.md") is False
    check = bundle.doc_checks["docs/qms-manual.md"]
    assert check.attested is False
    assert "sha256 mismatch" in check.reason
