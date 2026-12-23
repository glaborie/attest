# ADR 0006: Hosted inference API only, opt-in, with a deterministic offline stub

Status: accepted (2026-12-18).

## Context

Narrative generation is optional polish on a deterministic evidence pack. The pack itself must be reproducible, offline-testable and free to run, because tests, CI and the public demo cannot depend on a paid external model or a local GPU. The local machine is too tight for local inference (llama.cpp/vLLM) and the public image must stay small, non-root and CPU-only.

The narrative layer also has to satisfy the same evidence discipline as the pack: no invented citations, no unvalidated sentences, no key leaks, bounded cost and a deterministic fallback when a provider is unavailable or misconfigured. The evaluation gate measures citation precision and hallucinated citations on rendered output, so the model path must be filterable and fail-closed.

## Decision

1. **Hosted OpenAI-compatible API only.** When narrative generation is enabled, it calls any OpenAI-compatible `POST /chat/completions` endpoint over HTTP using the standard library. The provider is chosen by configuration, not by a vendor SDK: `LLM_BASE_URL` and `LLM_MODEL` select it and only `http`/`https` URLs with a host are accepted. Local inference (llama.cpp, vLLM) is explicitly out of scope; adding it later requires a new ADR and a measured cost/latency case.
2. **Opt-in, stub by default.** `LLM_ENABLED` defaults to false. In that mode `StubNarrator` produces one deterministic citation-bearing sentence per finding with no network and no cost. Tests, CI, `make check`, the eval gate and the public Cloud Run service all run with the stub. The hosted path is never exercised by required CI.
3. **Environment contract.** Configuration is read from environment variables; `.env` is gitignored and `.env.example` documents the contract. The Cloud Run deploy script sets the production values shown below; the installed application has the same defaults for the unspecified ones.

| Variable | Dev default | Cloud Run live value | Purpose |
| --- | --- | --- | --- |
| `LLM_ENABLED` | `false` | `false` | Opt-in gate; false uses `StubNarrator` |
| `LLM_BASE_URL` | empty (required when enabled) | `https://generativelanguage.googleapis.com/v1beta/openai` | OpenAI-compatible base URL |
| `LLM_MODEL` | empty (required when enabled) | `gemini-2.5-flash` | Model id sent in the request |
| `LLM_API_KEY` | empty | Secret Manager `attest-llm-api-key:latest` when present | Bearer key for the provider |
| `LLM_TIMEOUT_S` | `20` | `20` (default) | Per-request timeout |
| `LLM_MAX_RETRIES` | `2` | `2` (default) | Retries only on 429, 5xx and timeouts |
| `LLM_MAX_OUTPUT_TOKENS` | `1200` | `1200` (default) | Output cap per request |
| `LLM_MAX_TOKENS_PER_RUN` | `6000` | `6000` | Pre-call budget guard for one run |
| `LLM_MAX_TOKENS_PER_DAY` | `30000` | `30000` | Daily guard through the usage ledger |
| `LLM_PRICE_INPUT_USD_PER_1M` | `0` | `0` | Cost-estimate input price per 1M tokens |
| `LLM_PRICE_OUTPUT_USD_PER_1M` | `0` | `0` | Cost-estimate output price per 1M tokens |
| `LLM_USAGE_FILE` | `build/llm_usage.json` | `/tmp/llm_usage.json` | Append-only usage ledger path |

`LLM_BASE_URL` and `LLM_MODEL` are required when `LLM_ENABLED=true`; constructor validation raises before any request if they are missing or the URL is not `http`/`https` with a host. Setting real per-1M prices turns the usage ledger's token counts into an estimated USD cost; the defaults give zero cost for the stub and are configuration, not a claim of provider list price.
4. **Secret handling.** In development the key comes from `LLM_API_KEY` in the process environment (never committed; `.env` is gitignored). On Cloud Run it comes from Secret Manager `attest-llm-api-key`, bound with `--set-secrets LLM_API_KEY=attest-llm-api-key:latest` only when the secret exists; the runtime service account gets `roles/secretmanager.secretAccessor` on that secret only. Bootstrap and deploy scripts accept `LLM_API_KEY` only through stdin (`gcloud secrets versions add --data-file=-`) and never echo it. The key is excluded from `repr`, results, error strings and logs; tests assert redaction. No key is baked into the Docker image, the repository or the GitHub Actions workflow. Optional repository variables `ATTEST_LLM_ENABLED`, `ATTEST_LLM_BASE_URL`, `ATTEST_LLM_MODEL` change the deploy values, and enabling paid inference remains a human-reviewed deployment change.
5. **Budgets and cost accounting before and during the call.** Before any HTTP request, the narrator estimates the prompt token count plus `LLM_MAX_OUTPUT_TOKENS` and refuses the call if that would exceed `LLM_MAX_TOKENS_PER_RUN` or `LLM_MAX_TOKENS_PER_DAY` (checked against persisted daily usage). The usage ledger records request count, input/output/total tokens, model id and estimated USD cost per run/day, written to `LLM_USAGE_FILE`. `evaluation/report.json` exposes `cost_usd_per_pack` and `narrative_tokens`: both are 0 for the default stub and the public demo (measured token cost per pack 0.00 USD). The hosted provider's real bill is bounded by provider-side quotas plus these guards, the per-run/per-day budgets and the deployment budget alert in ADR 0005.
6. **Fail-closed behaviour and citation filtering.** Network failures, timeouts after retry or malformed provider payloads return `mode="unavailable"` with an empty narrative and an error that never contains the key; the deterministic evidence pack still ships with its own citations and ledger entry. Successful provider text passes through `validate_claims`: each sentence must carry a rule id that resolves to a finding and, when present, an evidence path owned by that finding in the verified bundle; any invalid sentence is dropped whole, never partially scored. Kept text must re-validate with zero hallucinated citations.
7. **Tests and CI remain offline.** The zero-network rule still stands for default runs: tests and CI use `StubNarrator` or `HostedNarrator` with a fake transport, assert budget rejection, retries, malformed payloads, key redaction and citation filtering, and never enable live inference. A live provider smoke is a manual, opt-in check and is not a required CI job or part of `make check`.

## Alternatives considered

- **Local llama.cpp or vLLM.** Rejected for this build: the local machine is too tight for reliable inference, the public demo is CPU-only and scale-to-zero, and a local model would inflate the image, cost and failure surface. It remains out of scope unless a later ADR justifies it with measurements.
- **Provider SDK dependency.** Rejected: the stdlib HTTP client to an OpenAI-compatible endpoint keeps the lockfile small, avoids a new runtime dependency and lets the provider be swapped by environment.
- **Mandatory LLM narrative.** Rejected: the deterministic pack, citation validator and ledger must stand without a model; narrating with an LLM is optional and never required to produce compliance evidence.
- **Browser-side model calls.** Rejected: keys must stay server-side and the demo is read-only and self-contained.
- **Hard-coded provider defaults in the app.** Rejected: `.env.example` leaves base URL and model empty so an operator cannot accidentally send data to an unintended endpoint; the Cloud Run deploy script makes the chosen hosted endpoint explicit.

## Consequences

- Tests, CI, `make check` and the public demo stay deterministic, offline and free; the report measures 0 tokens and 0.00 USD per pack for the default stub.
- A hosted narrative is available by configuration without code changes, with bounded spend, filtered citations and a fail-closed fallback.
- The live public demo runs `LLM_ENABLED=false`; no paid provider key is stored in the repository or image, and enabling hosted narration requires a deliberate secret and human-reviewed deployment change.
- Cost estimates depend on configured per-token prices; token counts are always exact as reported by the provider response, while USD is an operator-configurable estimate.
- No local inference path exists in v0.1; if a later requirement needs one, it needs a new ADR, image changes and new resource limits.
- The env contract is documented in `.env.example`, `docs/deploy.md` and the README; changing a variable name or default requires updating those docs and `tests/test_narrator.py`.
