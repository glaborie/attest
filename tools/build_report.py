#!/usr/bin/env python3
"""Render the static QA evaluation report from evaluation/report.json.

The renderer is deterministic: the same report JSON always produces the same
docs/report.md and docs/report.html. It uses only the standard library and never
calls the network. Run via ``make report`` or directly:

    uv run python tools/build_report.py --report evaluation/report.json --out-dir docs
    uv run python tools/build_report.py --check
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = ROOT / "evaluation" / "report.json"
DEFAULT_OUT_DIR = ROOT / "docs"
LIVE_URL = "https://attest-demo-zrwg3yd4wa-ew.a.run.app"
CLIENT = "Alpenrose Bank AG (fictional)"
SYSTEM = "CV-Screen"
DISCLAIMER = (
    "Fictional demo client. Technical evidence generated for a fictional scenario. "
    "Not a conformity assessment and not legal advice."
)

# (key, label, what it measures)
METRIC_INFO: tuple[tuple[str, str, str], ...] = (
    (
        "verdict_accuracy",
        "Verdict accuracy",
        "Derived status equals expected status over 39 base findings plus 17 single-control mutations.",
    ),
    ("verdict_cases", "Verdict cases", "Base expectations plus mutation rows evaluated."),
    (
        "verdict_correct",
        "Verdict correct",
        "Cases whose derived status matches the expected status.",
    ),
    (
        "retrieval_recall_at_5",
        "Retrieval recall@5",
        "Expected rule id appears in the top 5 SQLite FTS5 BM25 hits for the 80 golden questions.",
    ),
    ("retrieval_cases", "Retrieval cases", "Curated obligation questions evaluated (80)."),
    (
        "citation_precision",
        "Citation precision",
        "Valid citations kept by validate_claims divided by all citations in the rendered stub narrative.",
    ),
    ("citation_count", "Citation count", "Citations in the rendered stub narrative."),
    (
        "hallucinated_citations",
        "Hallucinated citations",
        "Invalid rule ids plus invalid evidence paths in the rendered narrative.",
    ),
    (
        "abstention_accuracy",
        "Abstention accuracy",
        "Missing-evidence obligations narrated as missing without a cited evidence path.",
    ),
    (
        "abstention_cases",
        "Abstention cases",
        "Obligations with status missing in the demo pack (7).",
    ),
    (
        "p50_latency_ms",
        "p50 latency",
        "Median wall time for load, evaluate and stub narrative across the timing runs; timing only, not deterministic across machines.",
    ),
    (
        "cost_usd_per_pack",
        "Cost per pack",
        "Narrative usage cost in USD; zero for the deterministic stub narrator.",
    ),
    (
        "narrative_tokens",
        "Narrative tokens",
        "Total input plus output tokens used by the narrator.",
    ),
)

COUNT_METRICS = {
    "verdict_cases",
    "verdict_correct",
    "retrieval_cases",
    "citation_count",
    "abstention_cases",
    "narrative_tokens",
}


def _threshold_label(key: str, thresholds: dict[str, Any]) -> str:
    if key == "verdict_accuracy":
        value = thresholds.get("verdict_accuracy_min")
        return f">= {value}" if value is not None else "not configured"
    if key == "retrieval_recall_at_5":
        value = thresholds.get("retrieval_recall_at_5_min")
        return f">= {value}" if value is not None else "not configured"
    if key == "hallucinated_citations":
        value = thresholds.get("hallucinated_citations_max")
        return f"<= {value}" if value is not None else "not configured"
    if key in COUNT_METRICS:
        return "Not gated (count)"
    return "Not gated (reported only)"


def _number(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        text = f"{value:.4f}".rstrip("0")
        if text.endswith("."):
            text += "0"
        return text
    return str(value)


def _measured_label(key: str, value: Any) -> str:
    if key in {
        "verdict_accuracy",
        "retrieval_recall_at_5",
        "citation_precision",
        "abstention_accuracy",
    }:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f"{_number(float(value))} ({float(value) * 100:.1f}%)"
    if key == "p50_latency_ms" and isinstance(value, (int, float)):
        return f"{float(value):.2f} ms"
    if key == "cost_usd_per_pack" and isinstance(value, (int, float)):
        return f"{float(value):.2f} USD"
    return _number(value)


def _gate_label(key: str, metrics: dict[str, Any], thresholds: dict[str, Any]) -> str:
    if key not in metrics:
        return "FAIL"
    value = float(metrics[key])
    if key == "verdict_accuracy":
        minimum = thresholds.get("verdict_accuracy_min")
        if minimum is None:
            return "FAIL"
        return "PASS" if value >= float(minimum) else "FAIL"
    if key == "retrieval_recall_at_5":
        minimum = thresholds.get("retrieval_recall_at_5_min")
        if minimum is None:
            return "FAIL"
        return "PASS" if value >= float(minimum) else "FAIL"
    if key == "hallucinated_citations":
        maximum = thresholds.get("hallucinated_citations_max")
        if maximum is None:
            return "FAIL"
        return "PASS" if value <= float(maximum) else "FAIL"
    if key in COUNT_METRICS:
        return "Reported only"
    return "Reported only"


def metric_rows(report: dict[str, Any]) -> list[dict[str, str]]:
    """Return every metric in the report with its threshold and gate state."""
    metrics: dict[str, Any] = report.get("metrics", {}) or {}
    thresholds: dict[str, Any] = report.get("thresholds", {}) or {}
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for key, label, description in METRIC_INFO:
        seen.add(key)
        present = key in metrics
        rows.append(
            {
                "key": key,
                "label": label,
                "description": description,
                "threshold": _threshold_label(key, thresholds),
                "measured": _measured_label(key, metrics[key])
                if present
                else "missing from report",
                "gate": _gate_label(key, metrics, thresholds) if present else "FAIL",
            }
        )
    # Never hide an unexpected metric: list extras after the known metrics.
    for key in sorted(metrics):
        if key in seen:
            continue
        value = metrics[key]
        rows.append(
            {
                "key": key,
                "label": key,
                "description": "Metric reported by the evaluation runner.",
                "threshold": "Not gated (reported only)",
                "measured": _measured_label(key, value),
                "gate": "Reported only",
            }
        )
    return rows


def _details_list(report: dict[str, Any], key: str) -> list[str]:
    details: dict[str, Any] = report.get("details", {}) or {}
    value = details.get(key, [])
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def _gate_failures(report: dict[str, Any]) -> list[str]:
    gate: dict[str, Any] = report.get("gate", {}) or {}
    failures = gate.get("failures", [])
    if isinstance(failures, list):
        return [str(item) for item in failures]
    return [str(failures)]


def _gate_passed(report: dict[str, Any]) -> bool:
    gate: dict[str, Any] = report.get("gate", {}) or {}
    return bool(gate.get("passed"))


def _known_lines(report: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for label, key in (
        ("Verdict misses", "verdict_misses"),
        ("Retrieval misses", "retrieval_misses"),
        ("Abstention misses", "abstention_misses"),
    ):
        values = _details_list(report, key)
        lines.append(f"- **{label}:** {', '.join(values) if values else 'None'}")
    dropped = (report.get("details", {}) or {}).get("dropped_claims", 0)
    lines.append(f"- **Dropped claims:** {dropped}")
    return lines


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def render_markdown(report: dict[str, Any]) -> str:
    """Render the full static report as Markdown from the report object."""
    rows = metric_rows(report)
    gate = "PASS" if _gate_passed(report) else "FAIL"
    failures = _gate_failures(report)
    lines: list[str] = [
        f"# Attest evaluation report: {SYSTEM}",
        "",
        f"**Client:** {CLIENT}  ",
        f"**System:** {SYSTEM}  ",
        f"**Pack id:** `{report.get('pack_id', 'unknown')}`  ",
        f"**Content digest:** `{report.get('content_digest', 'unknown')}`  ",
        f"**Live read-only demo:** {LIVE_URL}",
        "",
        f"> {DISCLAIMER}",
        "",
        f"## Gate: {gate}",
        "",
    ]
    if failures:
        lines.append("Failing gate checks:")
        lines.extend(f"- {_md_cell(item)}" for item in failures)
    else:
        lines.append(
            "All three hard gates pass: hallucinated citations at most 0, "
            "verdict accuracy at least 1.0, retrieval recall@5 at least 0.95. "
            "Every metric in `evaluation/report.json` is listed below with its threshold and measured value."
        )
    lines.extend(
        [
            "",
            "## Metrics and thresholds",
            "",
            "| Metric | What it measures | Threshold | Measured | Gate |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for row in rows:
        lines.append(
            "| "
            + " | ".join(
                _md_cell(row[column])
                for column in ("key", "description", "threshold", "measured", "gate")
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "No metric in the report is hidden: key counts and latency are shown next to the gated "
            "metrics, and any future metric added to `evaluation/report.json` is appended automatically.",
            "",
            "## Method",
            "",
            "- **Verdict accuracy:** compare the engine's derived status with expected status over the "
            "39 base findings (`evaluation/golden.json`) and the affected rule in each of the 17 "
            "single-control mutations (`golden/mutations.yaml`); 56 cases in total.",
            "- **Retrieval:** SQLite FTS5 BM25 over the 41 vendored rules; 80 curated obligation "
            "questions (two phrasings for each of the 39 applicable rules plus two cross-rule rows) "
            "written without rule ids or article numbers; recall@5 checks the expected rule id in the top five hits.",
            "- **Citations:** the deterministic stub narrator writes one citation-bearing sentence per "
            "finding (39 sentences). `validate_claims` checks each sentence: every cited rule id must "
            "be a finding in the pack and every cited evidence path must belong to that finding in the "
            "verified bundle. A bad citation drops the whole sentence, never partially scores it.",
            "- **Abstention:** each of the 7 missing-evidence obligations must be narrated as missing "
            "and must not carry a cited evidence path, so a polished sentence cannot hide missing evidence.",
            "- **Latency:** median of the timing runs for scenario load, evaluate and stub narrative; "
            "recorded for trend only and excluded from deterministic comparisons.",
            "- **Cost:** narrative usage from the deterministic stub (0 tokens, 0 USD); the hosted "
            "OpenAI-compatible path is opt-in, checks per-run and per-day token budgets before calling, "
            "and is disabled by default in tests, CI and the public demo.",
            "",
            "## Known failures and gaps",
            "",
            *_known_lines(report),
            "",
            "Retrieval misses are golden question ids whose expected rule id did not appear in the top "
            "five hits; they are shown above and are part of the published recall figure rather than "
            "hidden. The demo pack deliberately contains missing evidence: 7 of 39 obligations are "
            "`missing` and 4 are `not_applicable`, while 10 are `proven_by_scan` and 18 are "
            "`attested_by_document` with 0 `gap`.",
            "",
            "## Cost",
            "",
            f"- Measured narrative cost per pack: {_measured_label('cost_usd_per_pack', (report.get('metrics', {}) or {}).get('cost_usd_per_pack', 0))}",
            f"- Narrative tokens: {_measured_label('narrative_tokens', (report.get('metrics', {}) or {}).get('narrative_tokens', 0))}",
            "- Default mode is the deterministic stub narrator (no API key, no outbound call, no model spend).",
            "- The optional hosted path uses an OpenAI-compatible endpoint from `LLM_BASE_URL` and "
            "`LLM_MODEL`, with `LLM_API_KEY` from the environment or Secret Manager, per-run and per-day "
            "token budgets, a usage ledger and fail-closed `unavailable` handling.",
            "- The live demo runs `LLM_ENABLED=false` on Cloud Run with scale-to-zero, at most one "
            "instance, 1 vCPU and 512 MiB, plus a 5 CHF monthly budget alert in the GCP project.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "uv sync",
            "make report   # evaluation/report.json, docs/report.md, docs/report.html",
            "make check    # lint, types, rules, lessons, eval gate, report check, security, tests, demo",
            "```",
            "",
            "The pack is deterministic: `content_digest` is "
            f"`{report.get('content_digest', 'unknown')}` and pack id is "
            f"`{report.get('pack_id', 'unknown')}`. `p50_latency_ms` is the only value expected to "
            "change between runs; `tools/build_report.py` is deterministic for a given report JSON.",
            "",
            "See also: [README](../README.md), [report.html](report.html), [QA policy](QA.md), "
            "[deployment notes](deploy.md).",
            "",
        ]
    )
    return "\n".join(lines)


def _h(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _badge(gate: str) -> str:
    css = "badge-pass" if gate == "PASS" else "badge-fail" if gate == "FAIL" else "badge-muted"
    return f'<span class="badge {css}">{_h(gate)}</span>'


def render_html(report: dict[str, Any]) -> str:
    """Render a self-contained static HTML report page."""
    metrics: dict[str, Any] = report.get("metrics", {}) or {}
    rows = metric_rows(report)
    passed = _gate_passed(report)
    gate_text = "PASS" if passed else "FAIL"
    gate_class = "gate-pass" if passed else "gate-fail"
    failures = _gate_failures(report)
    verdict_misses = _details_list(report, "verdict_misses")
    retrieval_misses = _details_list(report, "retrieval_misses")
    abstention_misses = _details_list(report, "abstention_misses")
    dropped = (report.get("details", {}) or {}).get("dropped_claims", 0)

    def headline(key: str) -> str:
        return _measured_label(key, metrics.get(key, 0))

    metric_table = "\n".join(
        (
            f'<tr data-metric="{_h(row["key"])}">'
            f'<th scope="row"><code>{_h(row["key"])}</code><br>'
            f'<span class="metric-label">{_h(row["label"])}</span></th>'
            f"<td>{_h(row['description'])}</td>"
            f'<td class="nowrap">{_h(row["threshold"])}</td>'
            f'<td class="num">{_h(row["measured"])}</td>'
            f"<td>{_badge(row['gate'])}</td>"
            "</tr>"
        )
        for row in rows
    )
    failure_block = ""
    if failures:
        items = "".join(f"<li>{_h(item)}</li>" for item in failures)
        failure_block = (
            f'<div class="callout bad"><strong>Gate failures</strong><ul>{items}</ul></div>'
        )

    def miss_chips(values: list[str]) -> str:
        if not values:
            return '<span class="muted">None</span>'
        return " ".join(f'<code class="chip">{_h(value)}</code>' for value in values)

    html_text = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Attest evaluation report: {_h(SYSTEM)} (fictional client)</title>
<style>
:root {{
  color-scheme: light dark;
  --bg: #f7f8fa; --surface: #ffffff; --surface-2: #eef1f5;
  --ink: #161b22; --muted: #4b5563; --border: #c9d1d9;
  --accent: #0b4f8a; --accent-soft: #e3edf9;
  --ok-bg: #e3f4e8; --ok-ink: #14532d;
  --bad-bg: #fbe3e3; --bad-ink: #7f1d1d;
  --warn-bg: #fdecd2; --warn-ink: #7c3a00;
  --radius: 10px;
  --font: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: #0f141a; --surface: #171e27; --surface-2: #1f2935;
    --ink: #e6edf5; --muted: #b3c0cf; --border: #3a4657;
    --accent: #7cc0ff; --accent-soft: #12304c;
    --ok-bg: #123524; --ok-ink: #b9f3ce;
    --bad-bg: #4c1d1d; --bad-ink: #ffd1d1;
    --warn-bg: #4a2c08; --warn-ink: #ffd7a3;
  }}
}}
* {{ box-sizing: border-box; }}
html {{ font-family: var(--font); line-height: 1.55; }}
body {{ margin: 0; background: var(--bg); color: var(--ink); }}
a {{ color: var(--accent); }}
a:hover {{ text-decoration-thickness: 2px; }}
code {{ font-family: var(--mono); font-size: 0.88em; overflow-wrap: anywhere; }}
.wrap {{ width: min(1120px, 100% - 2rem); margin-inline: auto; }}
.site-header {{ background: var(--surface); border-bottom: 1px solid var(--border); padding: 1.5rem 0 1.3rem; }}
.eyebrow {{ margin: 0 0 0.25rem; color: var(--muted); font-size: 0.8rem; letter-spacing: 0.05em; text-transform: uppercase; font-weight: 700; }}
h1 {{ margin: 0 0 0.45rem; font-size: clamp(1.5rem, 3vw, 2.15rem); line-height: 1.2; }}
h2 {{ margin: 0 0 0.8rem; font-size: 1.25rem; line-height: 1.25; }}
h3 {{ margin: 0 0 0.35rem; font-size: 1rem; }}
p {{ margin: 0.35rem 0 0.7rem; }}
.meta {{ margin: 0; color: var(--muted); font-size: 0.93rem; }}
.digest {{ overflow-wrap: anywhere; }}
main {{ padding: 1.4rem 0 2.2rem; display: grid; gap: 1.1rem; }}
section {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 1.1rem 1.2rem; }}
.disclaimer {{ border-left: 5px solid var(--accent); background: var(--accent-soft); border-radius: 8px; padding: 0.75rem 0.9rem; margin: 0.8rem 0 0; }}
.gate-row {{ display: flex; flex-wrap: wrap; align-items: center; gap: 0.7rem; margin-bottom: 0.8rem; }}
.gate {{ display: inline-flex; align-items: center; border-radius: 999px; padding: 0.22rem 0.75rem; font-size: 0.86rem; font-weight: 800; letter-spacing: 0.04em; }}
.gate-pass {{ background: var(--ok-bg); color: var(--ok-ink); }}
.gate-fail {{ background: var(--bad-bg); color: var(--bad-ink); }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 0.7rem; }}
.card {{ border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface-2); padding: 0.75rem 0.8rem; }}
.card-value {{ display: block; font-size: 1.35rem; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1.2; }}
.card-label {{ display: block; color: var(--muted); font-size: 0.82rem; font-weight: 600; margin-top: 0.15rem; }}
.table-wrap {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
th, td {{ text-align: left; vertical-align: top; padding: 0.5rem 0.55rem; border-bottom: 1px solid var(--border); }}
thead th {{ background: var(--surface-2); font-size: 0.8rem; letter-spacing: 0.02em; text-transform: uppercase; }}
tbody th {{ font-weight: 600; min-width: 12rem; }}
.metric-label {{ color: var(--muted); font-size: 0.82rem; font-weight: 500; }}
.num {{ font-variant-numeric: tabular-nums; white-space: nowrap; }}
.nowrap {{ white-space: nowrap; }}
.badge {{ display: inline-block; border-radius: 999px; padding: 0.1rem 0.5rem; font-size: 0.76rem; font-weight: 700; white-space: nowrap; }}
.badge-pass {{ background: var(--ok-bg); color: var(--ok-ink); }}
.badge-fail {{ background: var(--bad-bg); color: var(--bad-ink); }}
.badge-muted {{ background: var(--surface-2); color: var(--muted); }}
.callout {{ border-radius: 8px; padding: 0.65rem 0.8rem; margin: 0.7rem 0; }}
.callout.bad {{ background: var(--bad-bg); color: var(--bad-ink); }}
.callout ul {{ margin: 0.3rem 0 0; padding-left: 1.2rem; }}
.muted {{ color: var(--muted); }}
.chip {{ display: inline-block; background: var(--warn-bg); color: var(--warn-ink); border-radius: 6px; padding: 0.1rem 0.4rem; font-size: 0.85em; margin: 0 0.1rem 0.2rem 0; }}
.grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); gap: 0.9rem; }}
.method-list {{ margin: 0; padding-left: 1.15rem; }}
.method-list li {{ margin-bottom: 0.55rem; }}
.failure-row {{ display: flex; flex-wrap: wrap; gap: 0.55rem 1.2rem; margin: 0.5rem 0 0.8rem; font-size: 0.93rem; }}
pre {{ margin: 0.5rem 0 0; padding: 0.8rem 0.9rem; background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; overflow-x: auto; font-family: var(--mono); font-size: 0.84rem; line-height: 1.5; }}
.site-footer {{ border-top: 1px solid var(--border); padding: 1rem 0 1.6rem; color: var(--muted); font-size: 0.84rem; }}
@media (max-width: 640px) {{
  .wrap {{ width: min(1120px, 100% - 1.2rem); }}
  section {{ padding: 0.9rem; }}
  th, td {{ padding: 0.45rem 0.4rem; }}
}}
@media print {{
  body {{ background: #fff; color: #000; }}
  section {{ break-inside: avoid; }}
  a {{ color: #000; }}
}}
</style>
</head>
<body>
<header class="site-header">
  <div class="wrap">
    <p class="eyebrow">Attest evaluation report</p>
    <h1>{_h(SYSTEM)}: measured evidence quality</h1>
    <p class="meta">Client: <strong>{_h(CLIENT)}</strong> &middot; pack <code class="digest">{_h(report.get("pack_id", "unknown"))}</code></p>
    <p class="meta">Content digest: <code class="digest">{_h(report.get("content_digest", "unknown"))}</code></p>
    <p class="disclaimer">{_h(DISCLAIMER)}</p>
  </div>
</header>
<main class="wrap">
  <section aria-labelledby="gate-heading">
    <h2 id="gate-heading">Gate result</h2>
    <div class="gate-row">
      <span class="gate {gate_class}">{_h(gate_text)}</span>
      <span class="muted">Hard gates: verdict accuracy &gt;= 1.0, retrieval recall@5 &gt;= 0.95, hallucinated citations = 0</span>
    </div>
    {failure_block}
    <div class="cards">
      <div class="card"><span class="card-value">{_h(headline("verdict_accuracy"))}</span><span class="card-label">Verdict accuracy</span></div>
      <div class="card"><span class="card-value">{_h(headline("retrieval_recall_at_5"))}</span><span class="card-label">Retrieval recall@5</span></div>
      <div class="card"><span class="card-value">{_h(headline("citation_precision"))}</span><span class="card-label">Citation precision</span></div>
      <div class="card"><span class="card-value">{_h(headline("hallucinated_citations"))}</span><span class="card-label">Hallucinated citations</span></div>
      <div class="card"><span class="card-value">{_h(headline("abstention_accuracy"))}</span><span class="card-label">Abstention accuracy</span></div>
      <div class="card"><span class="card-value">{_h(headline("cost_usd_per_pack"))}</span><span class="card-label">Stub cost per pack</span></div>
    </div>
  </section>

  <section aria-labelledby="metrics-heading">
    <h2 id="metrics-heading">Metrics and thresholds</h2>
    <p class="muted">Every metric in <code>evaluation/report.json</code> is listed. Counts and timing rows are reported without a pass/fail gate; the three hard gates are marked PASS or FAIL.</p>
    <div class="table-wrap">
      <table>
        <thead><tr><th scope="col">Metric</th><th scope="col">What it measures</th><th scope="col">Threshold</th><th scope="col">Measured</th><th scope="col">Gate</th></tr></thead>
        <tbody>
{metric_table}
        </tbody>
      </table>
    </div>
  </section>

  <section aria-labelledby="method-heading">
    <h2 id="method-heading">Method</h2>
    <div class="grid-2">
      <ul class="method-list">
        <li><strong>Verdict accuracy.</strong> Compare derived status with expected status over 39 base findings and the affected rule in each of 17 single-control mutations (56 cases).</li>
        <li><strong>Retrieval.</strong> SQLite FTS5 BM25 over 41 vendored rules, 80 curated obligation questions with two phrasings per 39 applicable rules plus two cross-rule rows; questions contain no rule ids or article numbers.</li>
        <li><strong>Citations.</strong> Deterministic stub narrative with one citation per finding (39 citations). Any invalid rule id or evidence path drops the whole sentence; precision is kept citations divided by all citations.</li>
      </ul>
      <ul class="method-list">
        <li><strong>Abstention.</strong> The 7 missing-evidence obligations must be narrated as missing without a cited evidence path.</li>
        <li><strong>Latency.</strong> Median of the timing runs for load, evaluate and stub narrative; trend only and excluded from deterministic comparisons.</li>
        <li><strong>Cost.</strong> Stub usage is 0 tokens and 0 USD. Hosted narration is opt-in, budget-guarded before each call, logged to a usage ledger, and fails closed to unavailable with no key in errors.</li>
      </ul>
    </div>
  </section>

  <section aria-labelledby="failures-heading">
    <h2 id="failures-heading">Known failures and gaps</h2>
    <div class="failure-row">
      <div><strong>Verdict misses:</strong> {miss_chips(verdict_misses)}</div>
      <div><strong>Retrieval misses:</strong> {miss_chips(retrieval_misses)}</div>
      <div><strong>Abstention misses:</strong> {miss_chips(abstention_misses)}</div>
      <div><strong>Dropped claims:</strong> <code>{_h(dropped)}</code></div>
    </div>
    <p>Retrieval misses are golden question ids whose expected rule id did not appear in the top five hits; they are disclosed here and included in the published recall figure. The demo pack deliberately includes missing evidence: 7 of 39 obligations are <code>missing</code> and 4 are <code>not_applicable</code>, while 10 are <code>proven_by_scan</code> and 18 are <code>attested_by_document</code> with 0 <code>gap</code>.</p>
  </section>

  <section aria-labelledby="cost-heading">
    <h2 id="cost-heading">Cost and deployment assumptions</h2>
    <p>Measured narrative cost per pack: <strong>{_h(headline("cost_usd_per_pack"))}</strong> with <strong>{_h(headline("narrative_tokens"))}</strong> narrative tokens. The default is the deterministic stub narrator: no API key, no outbound call and no model spend.</p>
    <p>The optional hosted path uses any OpenAI-compatible endpoint from <code>LLM_BASE_URL</code> and <code>LLM_MODEL</code>, with <code>LLM_API_KEY</code> from the environment or Secret Manager, per-run and per-day token budgets, a usage ledger and fail-closed handling. The live Cloud Run demo runs with <code>LLM_ENABLED=false</code>, scale-to-zero, at most one instance, 1 vCPU, 512 MiB and a 5 CHF monthly budget alert.</p>
  </section>

  <section aria-labelledby="reproduce-heading">
    <h2 id="reproduce-heading">Reproduce</h2>
    <pre><code>uv sync
make report   # evaluation/report.json, docs/report.md, docs/report.html
make check    # lint, types, rules, lessons, eval gate, report check, security, tests, demo</code></pre>
    <p class="muted">The pack is deterministic: <code>content_digest</code> is <code class="digest">{_h(report.get("content_digest", "unknown"))}</code>. <code>p50_latency_ms</code> is the only field expected to change between evaluation runs; the renderer is deterministic for a given report JSON. See <a href="../README.md">README</a>, <a href="report.md">report.md</a>, <a href="QA.md">QA policy</a> and <a href="deploy.md">deployment notes</a>.</p>
  </section>
</main>
<footer class="site-footer">
  <div class="wrap">
    <p>Live read-only demo: <a href="{_h(LIVE_URL)}">{_h(LIVE_URL)}</a></p>
    <p>{_h(DISCLAIMER)}</p>
  </div>
</footer>
</body>
</html>
"""
    return html_text


def render_all(report: dict[str, Any]) -> dict[str, str]:
    """Return the rendered report files keyed by filename."""
    return {"report.md": render_markdown(report), "report.html": render_html(report)}


def write_outputs(report: dict[str, Any], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, content in render_all(report).items():
        path = out_dir / name
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written


def check_outputs(report: dict[str, Any], out_dir: Path) -> list[str]:
    problems: list[str] = []
    for name, expected in render_all(report).items():
        path = out_dir / name
        if not path.exists():
            problems.append(f"missing {path}")
        elif path.read_text(encoding="utf-8") != expected:
            problems.append(f"{path} is out of date; run make report")
    return problems


def load_report(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the static QA evaluation report")
    parser.add_argument("--report", default=None, help="evaluation report JSON path")
    parser.add_argument("--out-dir", default=None, help="directory for report.md and report.html")
    parser.add_argument(
        "--check", action="store_true", help="fail if generated files are missing or stale"
    )
    args = parser.parse_args(argv)
    report_path = Path(args.report) if args.report else DEFAULT_REPORT
    out_dir = Path(args.out_dir) if args.out_dir else DEFAULT_OUT_DIR
    report = load_report(report_path)
    if args.check:
        problems = check_outputs(report, out_dir)
        if problems:
            for problem in problems:
                print(problem, file=sys.stderr)
            return 1
        print(f"report artifacts up to date in {out_dir}")
        return 0
    written = write_outputs(report, out_dir)
    for path in written:
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
