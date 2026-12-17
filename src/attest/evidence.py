from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .models import Attestation, DocumentCheck


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


@dataclass
class Bundle:
    root: Path
    system: dict[str, Any]
    scope: dict[str, Any]
    manifest: list[Attestation]
    doc_checks: dict[str, DocumentCheck]

    @classmethod
    def load(cls, root: Path) -> Bundle:
        system = json.loads((root / "system.json").read_text(encoding="utf-8"))
        scope = yaml.safe_load((root / "scope.yaml").read_text(encoding="utf-8")) or {}
        raw = yaml.safe_load((root / "evidence-manifest.yaml").read_text(encoding="utf-8")) or {}
        entries: list[Attestation] = []
        checks: dict[str, DocumentCheck] = {}
        for item in raw.get("documents", []):
            att = Attestation(**item)
            entries.append(att)
            path = root / att.path
            if not path.is_file():
                checks[att.path] = DocumentCheck(
                    path=att.path, attested=False, reason="file missing"
                )
                continue
            actual = sha256_file(path)
            if actual != att.sha256:
                checks[att.path] = DocumentCheck(
                    path=att.path,
                    attested=False,
                    reason=(f"sha256 mismatch (manifest {att.sha256[:12]}, file {actual[:12]})"),
                )
                continue
            checks[att.path] = DocumentCheck(
                path=att.path, attested=True, reason="hash verified and signer named"
            )
        return cls(root=root, system=system, scope=scope, manifest=entries, doc_checks=checks)

    def scan(self, name: str) -> dict[str, Any]:
        path = self.root / "scan" / f"{name}.json"
        if not path.is_file():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def is_attested(self, rel: str) -> bool:
        check = self.doc_checks.get(rel)
        return bool(check and check.attested)

    def attestation(self, rel: str) -> Attestation | None:
        for att in self.manifest:
            if att.path == rel:
                return att
        return None
