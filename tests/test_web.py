from __future__ import annotations

import html
import json
import shutil
import socket
import threading
import time
import urllib.request
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from attest.cli import build_parser, main
from attest.evaluate import evaluate
from attest.evidence import Bundle
from attest.ledger import append, read_entries, verify
from attest.models import Pack
from attest.web.app import GENERATED_AT, STATUS_LABELS, create_app

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"
RULES = ROOT / "rules"


@pytest.fixture(scope="module")
def pack() -> Pack:
    return evaluate(Bundle.load(SCENARIO), RULES, generated_at=GENERATED_AT)


@pytest.fixture(scope="module")
def ledger_file(tmp_path_factory: pytest.TempPathFactory, pack: Pack) -> Path:
    path = tmp_path_factory.mktemp("web-ledger") / "ledger.jsonl"
    payload = {
        "pack_id": pack.pack_id,
        "scenario": pack.scenario,
        "as_of": pack.as_of,
        "content_digest": pack.content_digest,
        "summary": pack.summary,
    }
    append(path, payload)
    append(path, payload)
    return path


@pytest.fixture(scope="module")
def app(ledger_file: Path):
    return create_app(ledger_path=ledger_file)


@pytest.fixture(scope="module")
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def latest_entry(path: Path) -> dict:
    return read_entries(path)[-1]


def test_home_renders_summary_counts_obligations_narrative_and_ledger(
    client: TestClient, ledger_file: Path, pack: Pack
) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    html_text = response.text
    assert "<!doctype html>" in html_text.lower()
    assert "Attest evidence pack demo" in html_text
    assert "Alpenrose Bank AG (fictional)" in html_text
    assert "fictional demo client" in html_text
    assert "Not a conformity assessment and not legal advice." in html_text
    assert 'id="count-all">39<' in html_text
    for key, count in {
        "proven_by_scan": 10,
        "attested_by_document": 18,
        "gap": 0,
        "missing": 7,
        "not_applicable": 4,
    }.items():
        assert f'id="count-{key}">{count}<' in html_text
        assert key in STATUS_LABELS
    assert html_text.count('class="finding"') == 39
    assert html_text.count('class="callout callout-missing"') == 7
    assert html_text.count('class="chip status-not_applicable"') == 4
    assert "reported as missing, not passed" in html_text
    assert "EU-LOG-001" in html_text and "EU-FRI-001" in html_text
    assert "Provision, checks and evidence for EU-LOG-001" in html_text
    assert "8ea990833fdc5250e2991991679a85e061a57a8cb00b4f3817a2dd584129e665" in html_text
    assert "Dr. M. Keller, Head of HR Technology" in html_text
    assert "scan/logging.json" in html_text
    remediation = next(f.remediation for f in pack.findings if f.remediation)
    assert html.escape(remediation) in html_text
    assert "39 valid citations kept, 0 dropped claims" in html_text
    assert "scan/logging.json" in html_text
    assert "Chain verified" in html_text
    assert latest_entry(ledger_file)["hash"] in html_text
    assert 'data-testid="ledger-hash"' in html_text
    assert 'href="/static/style.css"' in html_text
    assert 'src="/static/htmx.min.js"' in html_text
    assert 'src="http' not in html_text
    assert 'href="http' not in html_text
    assert 'src="//' not in html_text
    assert 'href="//' not in html_text
    assert "finma-aufsichtsmitteilung" in html_text  # source citation text, not a loaded asset
    assert 'aria-label="Filter obligations by status"' in html_text
    assert 'aria-current="page"' in html_text


def test_status_filter_full_page_renders_only_matching_obligations(client: TestClient) -> None:
    response = client.get("/?status=missing")
    assert response.status_code == 200
    html_text = response.text
    assert html_text.count('class="finding"') == 7
    assert 'id="finding-EU-FRI-001"' in html_text
    assert 'id="finding-EU-LOG-001"' not in html_text
    assert "Showing 7 of 39 obligations" in html_text
    assert "filter: Missing evidence" in html_text
    all_response = client.get("/?status=all")
    assert all_response.status_code == 200
    assert all_response.text.count('class="finding"') == 39


def test_htmx_partial_endpoint_filters_without_page_shell(client: TestClient) -> None:
    expected = {
        "proven_by_scan": 10,
        "attested_by_document": 18,
        "gap": 0,
        "missing": 7,
        "not_applicable": 4,
        "all": 39,
    }
    for status, count in expected.items():
        response = client.get(f"/obligations?status={status}")
        assert response.status_code == 200
        html_text = response.text
        assert "<html" not in html_text
        assert "<!doctype" not in html_text
        assert html_text.count('class="finding"') == count
        assert f"Showing {count} of 39 obligations" in html_text
    gap = client.get("/obligations?status=gap").text
    assert "No obligations match this filter." in gap
    proven = client.get("/obligations?status=proven_by_scan").text
    assert 'id="finding-EU-LOG-001"' in proven
    assert 'id="finding-EU-FRI-001"' not in proven


def test_unknown_status_filter_returns_400(client: TestClient) -> None:
    for path in ("/?status=bogus", "/obligations?status=../../etc", "/?status="):
        response = client.get(path)
        assert response.status_code == 400
        assert response.json()["detail"] == "unknown status filter"


def test_gap_and_temp_scenario_paths(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario"
    shutil.copytree(SCENARIO, scenario)
    logging_path = scenario / "scan" / "logging.json"
    logging = json.loads(logging_path.read_text(encoding="utf-8"))
    logging["retention_days"] = 90
    logging_path.write_text(json.dumps(logging, indent=2) + "\n", encoding="utf-8")
    ledger = tmp_path / "ledger.jsonl"
    app = create_app(scenario_dir=scenario, rules_dir=RULES, ledger_path=ledger)
    with TestClient(app) as local_client:
        response = local_client.get("/?status=gap")
        assert response.status_code == 200
        html_text = response.text
        assert html_text.count('class="finding"') == 1
        assert 'id="finding-EU-LOG-001"' in html_text
        assert 'class="callout callout-gap"' in html_text
        assert "A machine check failed" in html_text
        assert "Missing evidence" not in html_text.split('id="filter-status"')[1].split("</ul>")[0]
        home = local_client.get("/")
        assert 'id="count-gap">1<' in home.text
        assert 'id="count-proven_by_scan">9<' in home.text


def test_download_pack_json_includes_pack_and_ledger(client: TestClient, ledger_file: Path) -> None:
    response = client.get("/download/pack.json")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    assert "attest-evidence-pack.json" in response.headers["content-disposition"]
    data = response.json()
    assert data["pack_id"] == "attest-demo-bank-cv-screening-9007cb43"
    assert data["content_digest"] == (
        "9007cb43201f37c278044ac6daa914473e61246939526674fbbe266a938bfbbc"
    )
    assert data["generated_at"] == GENERATED_AT
    assert len(data["findings"]) == 39
    assert data["summary"]["missing"] == 7
    latest = latest_entry(ledger_file)
    assert data["ledger"] == {
        "seq": latest["seq"],
        "prev_hash": latest["prev_hash"],
        "entry_hash": latest["hash"],
        "verified": True,
    }


def test_download_pack_markdown_includes_ledger_hash(client: TestClient, ledger_file: Path) -> None:
    response = client.get("/download/pack.md")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "attachment" in response.headers["content-disposition"]
    assert "attest-evidence-pack.md" in response.headers["content-disposition"]
    text = response.text
    assert "EU-LOG-001" in text
    assert "CV-Screen" in text
    latest = latest_entry(ledger_file)
    assert f"Ledger entry {latest['seq']}: `{latest['hash']}` (verified)." in text


def test_download_ledger_summary_json(client: TestClient, ledger_file: Path) -> None:
    response = client.get("/download/ledger.json")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    latest = latest_entry(ledger_file)
    assert response.json() == {
        "available": True,
        "entries": 2,
        "seq": latest["seq"],
        "prev_hash": latest["prev_hash"],
        "entry_hash": latest["hash"],
        "verified": True,
        "errors": [],
    }
    assert verify(ledger_file) == []


def test_health_reports_pack_and_ledger_state(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "pack_id": "attest-demo-bank-cv-screening-9007cb43",
        "obligations": 39,
        "ledger_verified": True,
    }


def test_app_without_ledger_is_honest(tmp_path: Path) -> None:
    app = create_app(ledger_path=tmp_path / "missing-ledger.jsonl")
    with TestClient(app) as local_client:
        home = local_client.get("/")
        assert home.status_code == 200
        assert "Ledger not recorded yet" in home.text
        assert 'data-testid="ledger-hash"' not in home.text
        assert local_client.get("/health").json()["ledger_verified"] is None
        summary = local_client.get("/download/ledger.json").json()
        assert summary == {
            "available": False,
            "entries": 0,
            "seq": None,
            "prev_hash": None,
            "entry_hash": None,
            "verified": False,
            "errors": [],
        }
        pack_json = local_client.get("/download/pack.json").json()
        assert pack_json["ledger"] == {
            "seq": None,
            "prev_hash": None,
            "entry_hash": None,
            "verified": False,
        }
        markdown = local_client.get("/download/pack.md").text
        assert "Ledger entry" not in markdown


def test_tampered_ledger_is_hostile_and_flagged(tmp_path: Path, ledger_file: Path) -> None:
    tampered = tmp_path / "tampered.jsonl"
    lines = ledger_file.read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[0])
    entry["payload"]["summary"]["missing"] = 0
    lines[0] = json.dumps(entry, sort_keys=True, separators=(",", ":"))
    tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert verify(tampered) != []
    app = create_app(ledger_path=tampered)
    with TestClient(app) as local_client:
        home = local_client.get("/")
        assert home.status_code == 200
        assert "Verification failed" in home.text
        assert "hash mismatch" in home.text
        assert local_client.get("/health").json()["ledger_verified"] is False
        summary = local_client.get("/download/ledger.json").json()
        assert summary["available"] is True
        assert summary["verified"] is False
        assert summary["errors"]
        assert local_client.get("/download/pack.json").json()["ledger"]["verified"] is False


def test_static_assets_are_local(client: TestClient) -> None:
    css = client.get("/static/style.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]
    assert "prefers-color-scheme" in css.text
    assert "http://" not in css.text and "https://" not in css.text
    htmx = client.get("/static/htmx.min.js")
    assert htmx.status_code == 200
    assert len(htmx.text) > 40000
    assert "htmx" in htmx.text.lower()
    readme = client.get("/static/README.md")
    assert readme.status_code == 200
    assert "htmx 2.0.4" in readme.text
    assert "e209dda5c8235479f3166defc7750e1dbcd5a5c1808b7792fc2e6733768fb447" in readme.text


def test_no_write_endpoints(client: TestClient, app) -> None:
    for route in app.routes:
        methods = set(getattr(route, "methods", set()) or set())
        assert methods <= {"GET", "HEAD", "OPTIONS"}
    for method in ("post", "put", "patch", "delete"):
        response = client.request(method, "/")
        assert response.status_code == 405


def test_serve_cli_passes_host_port_and_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, object] = {}

    def fake_run(app, host=None, port=None, log_level=None):  # type: ignore[no-untyped-def]
        captured.update(app=app, host=host, port=port, log_level=log_level)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    rc = main(
        [
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            "0",
            "--log-level",
            "warning",
            "--ledger",
            str(tmp_path / "ledger.jsonl"),
        ]
    )
    assert rc == 0
    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 0
    assert captured["log_level"] == "warning"
    assert getattr(captured["app"], "title", None) == "Attest evidence pack demo"


def test_serve_default_port_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PORT", "8123")
    args = build_parser().parse_args(["serve"])
    assert args.port == 8123
    assert args.host == "127.0.0.1"
    monkeypatch.delenv("PORT")
    assert build_parser().parse_args(["serve"]).port == 8000


def test_uvicorn_serves_on_ephemeral_port(ledger_file: Path) -> None:
    app = create_app(ledger_path=ledger_file)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.time() + 8
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    try:
        assert server.started
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as response:
            data = json.loads(response.read().decode("utf-8"))
            assert response.status == 200
            assert data == {
                "ok": True,
                "pack_id": "attest-demo-bank-cv-screening-9007cb43",
                "obligations": 39,
                "ledger_verified": True,
            }
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()


def test_create_app_reads_scenario_rules_and_ledger_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ATTEST_SCENARIO", str(SCENARIO))
    monkeypatch.setenv("ATTEST_RULES", str(RULES))
    monkeypatch.setenv("ATTEST_LEDGER", str(tmp_path / "env-ledger.jsonl"))
    app = create_app()
    with TestClient(app) as local_client:
        response = local_client.get("/")
        assert response.status_code == 200
        assert response.text.count('class="finding"') == 39
        assert local_client.get("/health").json()["obligations"] == 39
