from __future__ import annotations

import copy
import html
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = ROOT / "evaluation" / "report.json"
DOCS = ROOT / "docs"


def _load_build_report() -> Any:
    path = ROOT / "tools" / "build_report.py"
    spec = importlib.util.spec_from_file_location("attest_build_report", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BR = _load_build_report()


def _report() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    return data


def test_committed_report_matches_rendered_artifacts() -> None:
    report = _report()
    md = (DOCS / "report.md").read_text(encoding="utf-8")
    html_text = (DOCS / "report.html").read_text(encoding="utf-8")
    assert BR.render_markdown(report) == md
    assert BR.render_html(report) == html_text


def test_render_is_deterministic() -> None:
    report = _report()
    assert BR.render_markdown(report) == BR.render_markdown(copy.deepcopy(report))
    assert BR.render_html(report) == BR.render_html(copy.deepcopy(report))
    assert BR.render_all(report) == {
        "report.md": BR.render_markdown(report),
        "report.html": BR.render_html(report),
    }


def test_every_metric_is_listed_with_threshold_and_measured_value() -> None:
    report = _report()
    rows = BR.metric_rows(report)
    assert {row["key"] for row in rows} == set(report["metrics"])
    md = BR.render_markdown(report)
    html_text = BR.render_html(report)
    for row in rows:
        assert row["key"] in md
        assert row["key"] in html_text
        assert row["threshold"] in md
        assert html.escape(row["threshold"]) in html_text
        assert row["measured"] in md
        assert html.escape(row["measured"]) in html_text
    assert "| verdict_accuracy |" in md
    assert ">= 1.0" in md
    assert ">= 0.95" in md
    assert "<= 0" in md
    assert "1.0 (100.0%)" in md
    assert "0.975 (97.5%)" in md
    assert "0.00 USD" in md
    assert "Not gated (reported only)" in md


def test_unknown_metric_is_appended_not_hidden() -> None:
    report = _report()
    report["metrics"]["future_metric"] = 0.42
    rows = BR.metric_rows(report)
    keys = [row["key"] for row in rows]
    assert keys[-1] == "future_metric"
    row = rows[-1]
    assert row["threshold"] == "Not gated (reported only)"
    assert row["measured"] == "0.42"
    assert "future_metric" in BR.render_markdown(report)
    assert "future_metric" in BR.render_html(report)


def test_missing_metric_is_shown_as_failing_row() -> None:
    report = _report()
    del report["metrics"]["verdict_accuracy"]
    rows = BR.metric_rows(report)
    row = next(item for item in rows if item["key"] == "verdict_accuracy")
    assert row["measured"] == "missing from report"
    assert row["gate"] == "FAIL"
    assert "missing from report" in BR.render_markdown(report)
    assert "missing from report" in BR.render_html(report)


def test_failed_gate_is_rendered_with_failures() -> None:
    report = _report()
    report["metrics"]["hallucinated_citations"] = 2
    report["gate"] = {
        "passed": False,
        "failures": ["hallucinated_citations 2 > 0", "verdict_accuracy 0.9 < 1.0"],
    }
    md = BR.render_markdown(report)
    html_text = BR.render_html(report)
    assert "## Gate: FAIL" in md
    assert "hallucinated_citations 2 > 0" in md
    assert "verdict_accuracy 0.9 < 1.0" in md
    assert "gate-fail" in html_text
    assert "Gate failures" in html_text
    assert "hallucinated_citations 2 &gt; 0" in html_text
    bad_row = next(row for row in BR.metric_rows(report) if row["key"] == "hallucinated_citations")
    assert bad_row["gate"] == "FAIL"


def test_known_failures_are_published_in_both_outputs() -> None:
    report = _report()
    md = BR.render_markdown(report)
    html_text = BR.render_html(report)
    assert "Q-066" in md and "Q-076" in md
    assert "Q-066" in html_text and "Q-076" in html_text
    assert "Verdict misses:** None" in md
    assert "Abstention misses:** None" in md
    assert "Dropped claims:** 0" in md
    assert "7 of 39 obligations" in md
    assert "7 of 39 obligations" in html_text
    assert "0 `gap`" in md
    assert "0 <code>gap</code>" in html_text


def test_public_text_has_disclaimer_and_no_em_dashes() -> None:
    report = _report()
    md = BR.render_markdown(report)
    html_text = BR.render_html(report)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for text in (md, html_text, readme):
        assert "\u2014" not in text
        assert "Alpenrose Bank AG (fictional)" in text
    assert "Not a conformity assessment and not legal advice." in md
    assert "Not a conformity assessment and not legal advice." in html_text
    assert "fictional demo client" in md.lower()
    assert "fictional demo client" in html_text.lower()
    assert "https://attest-demo-zrwg3yd4wa-ew.a.run.app" in readme
    assert "https://attest-demo-zrwg3yd4wa-ew.a.run.app" in md
    assert "https://attest-demo-zrwg3yd4wa-ew.a.run.app" in html_text


def test_html_report_is_self_contained_and_escaped() -> None:
    report = _report()
    html_text = BR.render_html(report)
    assert "<style>" in html_text and "</style>" in html_text
    assert "<script" not in html_text.lower()
    assert 'src="http' not in html_text
    assert "<link" not in html_text.lower()
    urls = set(re.findall(r"https?://[^\s\"'<>]+", html_text))
    assert urls == {BR.LIVE_URL}
    report["pack_id"] = "<script>alert(1)</script>"
    escaped = BR.render_html(report)
    assert "<script>alert(1)</script>" not in escaped
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in escaped


def test_cli_writes_and_checks_artifacts(tmp_path: Path, capsys: Any) -> None:
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(_report()), encoding="utf-8")
    out_dir = tmp_path / "docs"
    assert BR.main(["--report", str(report_path), "--out-dir", str(out_dir), "--check"]) == 1
    assert "missing" in capsys.readouterr().err

    assert BR.main(["--report", str(report_path), "--out-dir", str(out_dir)]) == 0
    written = capsys.readouterr().out
    assert "report.md" in written and "report.html" in written
    assert BR.main(["--report", str(report_path), "--out-dir", str(out_dir), "--check"]) == 0
    assert "up to date" in capsys.readouterr().out

    (out_dir / "report.md").write_text("stale\n", encoding="utf-8")
    assert BR.main(["--report", str(report_path), "--out-dir", str(out_dir), "--check"]) == 1
    err = capsys.readouterr().err
    assert "out of date" in err and "report.md" in err


def test_makefile_report_target_regenerates_data_and_page() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    report_target = makefile.split("report:", 1)[1].split("\n\n", 1)[0]
    assert "python -m attest.evals --out evaluation/report.json" in report_target
    assert "tools/build_report.py" in report_target
    assert "--out-dir docs" in report_target
    check_target = makefile.split("report-check:", 1)[1].split("\n\n", 1)[0]
    assert "--check" in check_target
    check_line = next(line for line in makefile.splitlines() if line.startswith("check:"))
    assert "report-check" in check_line
