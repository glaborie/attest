"""Read-only evidence pack demo (FastAPI + Jinja2 + vendored HTMX).

One scenario only (demo-bank-cv-screening), no login, no write endpoints. Filters are plain
links with a query parameter that HTMX upgrades to a partial refresh of ``#obligations``. All
content comes from the deterministic engine and the offline stub narrator.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ..evaluate import evaluate
from ..evidence import Bundle
from ..ledger import read_entries, verify
from ..models import Finding, Pack, Status
from ..narrator import StubNarrator
from ..pack import render_markdown

PACKAGE_ROOT = Path(__file__).resolve().parents[3]
WEB_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"
DEFAULT_SCENARIO = PACKAGE_ROOT / "scenarios" / "demo-bank-cv-screening"
DEFAULT_RULES = PACKAGE_ROOT / "rules"
DEFAULT_LEDGER = PACKAGE_ROOT / "build" / "ledger.jsonl"
GENERATED_AT = "2028-01-15T12:00:00Z"

STATUS_LABELS: dict[str, str] = {
    Status.PROVEN_BY_SCAN.value: "Proven by scan",
    Status.ATTESTED_BY_DOCUMENT.value: "Attested by document",
    Status.GAP.value: "Gap (failed check)",
    Status.MISSING.value: "Missing evidence",
    Status.NOT_APPLICABLE.value: "Not applicable",
}


def _ledger_snapshot(path: Path) -> dict[str, Any]:
    exists = path.is_file()
    entries = read_entries(path) if exists else []
    errors = verify(path) if exists else []
    latest = entries[-1] if entries else None
    return {
        "available": latest is not None,
        "path": str(path),
        "entries": len(entries),
        "seq": latest.get("seq") if latest else None,
        "prev_hash": latest.get("prev_hash") if latest else None,
        "hash": latest.get("hash") if latest else None,
        "verified": latest is not None and not errors,
        "errors": errors,
    }


def create_app(
    scenario_dir: Path | str | None = None,
    rules_dir: Path | str | None = None,
    ledger_path: Path | str | None = None,
) -> FastAPI:
    """Build the read-only app for one scenario and one ledger path."""
    scenario = (
        Path(scenario_dir)
        if scenario_dir is not None
        else Path(os.environ.get("ATTEST_SCENARIO", str(DEFAULT_SCENARIO)))
    )
    rules = (
        Path(rules_dir)
        if rules_dir is not None
        else Path(os.environ.get("ATTEST_RULES", str(DEFAULT_RULES)))
    )
    if ledger_path is not None:
        ledger_file = Path(ledger_path)
    else:
        ledger_file = Path(os.environ.get("ATTEST_LEDGER", str(DEFAULT_LEDGER)))

    bundle = Bundle.load(scenario)
    pack: Pack = evaluate(bundle, rules, generated_at=GENERATED_AT)
    narrative = StubNarrator().generate(pack, bundle)
    report = narrative.report
    citation_valid = report.valid_citations if report is not None else 0
    dropped_claims = len(report.dropped_claims) if report is not None else 0
    counts: dict[str, int] = {
        status.value: sum(1 for finding in pack.findings if finding.status is status)
        for status in Status
    }
    total = len(pack.findings)

    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app = FastAPI(
        title="Attest evidence pack demo",
        description="Read-only demo of a deterministic evidence pack.",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def findings_for(status: str) -> list[Finding]:
        if status == "all":
            return list(pack.findings)
        if status not in STATUS_LABELS:
            raise HTTPException(status_code=400, detail="unknown status filter")
        return [finding for finding in pack.findings if finding.status.value == status]

    def context(request: Request, status: str, findings: list[Finding]) -> dict[str, Any]:
        filters = [("all", "All", total)] + [
            (key, label, counts[key]) for key, label in STATUS_LABELS.items()
        ]
        return {
            "request": request,
            "pack": pack,
            "narrative_text": narrative.text,
            "citation_valid": citation_valid,
            "dropped_claims": dropped_claims,
            "ledger": _ledger_snapshot(ledger_file),
            "findings": findings,
            "total": total,
            "status_labels": STATUS_LABELS,
            "filters": filters,
            "selected": status,
            "counts": counts,
            "status_cards": [(key, label, counts[key]) for key, label in STATUS_LABELS.items()],
        }

    def ledger_payload() -> dict[str, Any]:
        ledger = _ledger_snapshot(ledger_file)
        return {
            "available": ledger["available"],
            "entries": ledger["entries"],
            "seq": ledger["seq"],
            "prev_hash": ledger["prev_hash"],
            "entry_hash": ledger["hash"],
            "verified": ledger["verified"],
            "errors": ledger["errors"],
        }

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, status: str = "all") -> HTMLResponse:
        findings = findings_for(status)
        return templates.TemplateResponse(request, "index.html", context(request, status, findings))

    @app.get("/obligations", response_class=HTMLResponse)
    def obligations(request: Request, status: str = "all") -> HTMLResponse:
        findings = findings_for(status)
        return templates.TemplateResponse(
            request, "partials/obligations.html", context(request, status, findings)
        )

    @app.get("/download/pack.json")
    def download_pack_json() -> Response:
        payload = pack.model_dump(mode="json")
        ledger = ledger_payload()
        payload["ledger"] = {
            "seq": ledger["seq"],
            "prev_hash": ledger["prev_hash"],
            "entry_hash": ledger["entry_hash"],
            "verified": ledger["verified"],
        }
        return JSONResponse(
            payload,
            headers={"Content-Disposition": 'attachment; filename="attest-evidence-pack.json"'},
        )

    @app.get("/download/pack.md")
    def download_pack_md() -> Response:
        text = render_markdown(pack)
        ledger = ledger_payload()
        if ledger["available"]:
            state = "verified" if ledger["verified"] else "verification failed"
            text += (
                f"\n\n---\n\nLedger entry {ledger['seq']}: `{ledger['entry_hash']}` ({state}).\n"
            )
        return Response(
            content=text,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="attest-evidence-pack.md"'},
        )

    @app.get("/download/ledger.json")
    def download_ledger_json() -> Response:
        return JSONResponse(
            ledger_payload(),
            headers={"Content-Disposition": 'attachment; filename="attest-ledger.json"'},
        )

    @app.get("/health")
    def health() -> dict[str, Any]:
        ledger = _ledger_snapshot(ledger_file)
        return {
            "ok": True,
            "pack_id": pack.pack_id,
            "obligations": total,
            "ledger_verified": ledger["verified"] if ledger["available"] else None,
        }

    return app


app = create_app()
