# Attest evaluation report: CV-Screen

**Client:** Alpenrose Bank AG (fictional)  
**System:** CV-Screen  
**Pack id:** `attest-demo-bank-cv-screening-9007cb43`  
**Content digest:** `9007cb43201f37c278044ac6daa914473e61246939526674fbbe266a938bfbbc`  
**Live read-only demo:** https://attest-demo-zrwg3yd4wa-ew.a.run.app

> Fictional demo client. Technical evidence generated for a fictional scenario. Not a conformity assessment and not legal advice.

## Gate: PASS

All three hard gates pass: hallucinated citations at most 0, verdict accuracy at least 1.0, retrieval recall@5 at least 0.95. Every metric in `evaluation/report.json` is listed below with its threshold and measured value.

## Metrics and thresholds

| Metric | What it measures | Threshold | Measured | Gate |
| --- | --- | --- | --- | --- |
| verdict_accuracy | Derived status equals expected status over 39 base findings plus 17 single-control mutations. | >= 1.0 | 1.0 (100.0%) | PASS |
| verdict_cases | Base expectations plus mutation rows evaluated. | Not gated (count) | 56 | Reported only |
| verdict_correct | Cases whose derived status matches the expected status. | Not gated (count) | 56 | Reported only |
| retrieval_recall_at_5 | Expected rule id appears in the top 5 SQLite FTS5 BM25 hits for the 80 golden questions. | >= 0.95 | 0.975 (97.5%) | PASS |
| retrieval_cases | Curated obligation questions evaluated (80). | Not gated (count) | 80 | Reported only |
| citation_precision | Valid citations kept by validate_claims divided by all citations in the rendered stub narrative. | Not gated (reported only) | 1.0 (100.0%) | Reported only |
| citation_count | Citations in the rendered stub narrative. | Not gated (count) | 39 | Reported only |
| hallucinated_citations | Invalid rule ids plus invalid evidence paths in the rendered narrative. | <= 0 | 0 | PASS |
| abstention_accuracy | Missing-evidence obligations narrated as missing without a cited evidence path. | Not gated (reported only) | 1.0 (100.0%) | Reported only |
| abstention_cases | Obligations with status missing in the demo pack (7). | Not gated (count) | 7 | Reported only |
| p50_latency_ms | Median wall time for load, evaluate and stub narrative across the timing runs; timing only, not deterministic across machines. | Not gated (reported only) | 16.77 ms | Reported only |
| cost_usd_per_pack | Narrative usage cost in USD; zero for the deterministic stub narrator. | Not gated (reported only) | 0.00 USD | Reported only |
| narrative_tokens | Total input plus output tokens used by the narrator. | Not gated (count) | 0 | Reported only |

No metric in the report is hidden: key counts and latency are shown next to the gated metrics, and any future metric added to `evaluation/report.json` is appended automatically.

## Method

- **Verdict accuracy:** compare the engine's derived status with expected status over the 39 base findings (`evaluation/golden.json`) and the affected rule in each of the 17 single-control mutations (`golden/mutations.yaml`); 56 cases in total.
- **Retrieval:** SQLite FTS5 BM25 over the 41 vendored rules; 80 curated obligation questions (two phrasings for each of the 39 applicable rules plus two cross-rule rows) written without rule ids or article numbers; recall@5 checks the expected rule id in the top five hits.
- **Citations:** the deterministic stub narrator writes one citation-bearing sentence per finding (39 sentences). `validate_claims` checks each sentence: every cited rule id must be a finding in the pack and every cited evidence path must belong to that finding in the verified bundle. A bad citation drops the whole sentence, never partially scores it.
- **Abstention:** each of the 7 missing-evidence obligations must be narrated as missing and must not carry a cited evidence path, so a polished sentence cannot hide missing evidence.
- **Latency:** median of the timing runs for scenario load, evaluate and stub narrative; recorded for trend only and excluded from deterministic comparisons.
- **Cost:** narrative usage from the deterministic stub (0 tokens, 0 USD); the hosted OpenAI-compatible path is opt-in, checks per-run and per-day token budgets before calling, and is disabled by default in tests, CI and the public demo.

## Known failures and gaps

- **Verdict misses:** None
- **Retrieval misses:** Q-066, Q-076
- **Abstention misses:** None
- **Dropped claims:** 0

Retrieval misses are golden question ids whose expected rule id did not appear in the top five hits; they are shown above and are part of the published recall figure rather than hidden. The demo pack deliberately contains missing evidence: 7 of 39 obligations are `missing` and 4 are `not_applicable`, while 10 are `proven_by_scan` and 18 are `attested_by_document` with 0 `gap`.

## Cost

- Measured narrative cost per pack: 0.00 USD
- Narrative tokens: 0
- Default mode is the deterministic stub narrator (no API key, no outbound call, no model spend).
- The optional hosted path uses an OpenAI-compatible endpoint from `LLM_BASE_URL` and `LLM_MODEL`, with `LLM_API_KEY` from the environment or Secret Manager, per-run and per-day token budgets, a usage ledger and fail-closed `unavailable` handling.
- The live demo runs `LLM_ENABLED=false` on Cloud Run with scale-to-zero, at most one instance, 1 vCPU and 512 MiB, plus a 5 CHF monthly budget alert in the GCP project.

## Reproduce

```bash
uv sync
make report   # evaluation/report.json, docs/report.md, docs/report.html
make check    # lint, types, rules, lessons, eval gate, report check, security, tests, demo
```

The pack is deterministic: `content_digest` is `9007cb43201f37c278044ac6daa914473e61246939526674fbbe266a938bfbbc` and pack id is `attest-demo-bank-cv-screening-9007cb43`. `p50_latency_ms` is the only value expected to change between runs; `tools/build_report.py` is deterministic for a given report JSON.

See also: [README](../README.md), [report.html](report.html), [QA policy](QA.md), [deployment notes](deploy.md).
