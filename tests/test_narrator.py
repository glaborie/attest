from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from attest.citations import find_citations
from attest.evaluate import evaluate
from attest.evidence import Bundle
from attest.models import Pack, Status
from attest.narrator import (
    SYSTEM_PROMPT,
    HostedNarrator,
    HostedSettings,
    LlmUsage,
    NarrativeResult,
    OpenAICompatibleProvider,
    ProviderError,
    StubNarrator,
    _urllib_post,
    build_messages,
    evidence_paths,
    llm_enabled,
    narrator_from_env,
)

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"


@pytest.fixture(scope="module")
def bundle() -> Bundle:
    return Bundle.load(SCENARIO)


@pytest.fixture(scope="module")
def pack(bundle: Bundle) -> Pack:
    return evaluate(bundle, ROOT / "rules", generated_at="2028-01-15T12:00:00Z")


def fake_response(
    content: str, prompt_tokens: int | None = 100, completion_tokens: int | None = 50
) -> dict[str, Any]:
    response: dict[str, Any] = {"choices": [{"message": {"content": content}}]}
    if prompt_tokens is not None and completion_tokens is not None:
        response["usage"] = {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}
    return response


class RecordingTransport:
    def __init__(self, items: list[Any]):
        self.items = list(items)
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self, url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        self.calls.append({"url": url, "headers": headers, "payload": payload, "timeout": timeout})
        item = self.items.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


def make_settings(tmp_path: Path, **overrides: Any) -> HostedSettings:
    data: dict[str, Any] = {
        "base_url": "https://llm.example/v1",
        "model": "test-model",
        "api_key": "sk-secret-value",
        "usage_file": tmp_path / "llm_usage.json",
        "max_tokens_per_run": 100000,
        "max_tokens_per_day": 100000,
        "max_output_tokens": 100,
        "price_input_usd_per_1m": 1.0,
        "price_output_usd_per_1m": 2.0,
        "max_retries": 0,
    }
    data.update(overrides)
    return HostedSettings(**data)


# ---------------------------------------------------------------- stub narrator


def test_stub_narrative_is_deterministic_and_citation_clean(pack: Pack, bundle: Bundle) -> None:
    narrator = StubNarrator()
    first = narrator.generate(pack, bundle)
    second = narrator.generate(pack, bundle)
    assert first.mode == "stub"
    assert first.text == second.text
    assert first.error is None
    assert first.usage.total_tokens == 0
    report = first.report
    assert report is not None
    assert report.dropped_claims == []
    assert report.hallucinated_rule_ids == []
    assert report.unknown_evidence_paths == []
    assert first.text == report.render()
    cited = {c.rule_id for c in find_citations(first.text)}
    assert cited == {finding.rule_id for finding in pack.findings}
    assert "evidence is missing" in first.text.lower()
    assert "compliant" not in first.text.lower()


def test_stub_narrative_covers_every_status(tmp_path: Path, pack: Pack, bundle: Bundle) -> None:
    mutated = tmp_path / "scenario"
    import shutil

    shutil.copytree(SCENARIO, mutated)
    logging = json.loads((mutated / "scan" / "logging.json").read_text(encoding="utf-8"))
    logging["retention_days"] = 90
    (mutated / "scan" / "logging.json").write_text(json.dumps(logging), encoding="utf-8")
    mutated_bundle = Bundle.load(mutated)
    mutated_pack = evaluate(mutated_bundle, ROOT / "rules", generated_at="2028-01-15T12:00:00Z")
    assert {f.rule_id: f.status for f in mutated_pack.findings}["EU-LOG-001"] == Status.GAP
    result = StubNarrator().generate(mutated_pack, mutated_bundle)
    assert result.mode == "stub"
    assert result.report is not None and result.report.dropped_claims == []
    assert "machine check failed" in result.text
    assert "not applicable in this scope" in result.text
    assert "signed evidence verified" in result.text
    assert "machine checks passed" in result.text


def test_stub_narrative_returns_unavailable_if_validation_fails(
    monkeypatch: pytest.MonkeyPatch, pack: Pack, bundle: Bundle
) -> None:
    monkeypatch.setattr("attest.narrator.stub_narrative", lambda _pack: "Uncited statement.")
    result = StubNarrator().generate(pack, bundle)
    assert result.mode == "unavailable"
    assert result.error == "stub narrative failed citation validation"
    assert result.text == ""


def test_build_messages_shape_and_content(pack: Pack) -> None:
    messages = build_messages(pack)
    assert len(messages) == 2
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    payload = json.loads(messages[1]["content"])
    assert payload["client"].startswith("Alpenrose Bank")
    assert len(payload["obligations"]) == 39
    log = next(item for item in payload["obligations"] if item["rule_id"] == "EU-LOG-001")
    assert log["status"] == "proven_by_scan"
    assert "scan/logging.json" in log["evidence_paths"]
    assert len(log["requirement"]) <= 280


def test_evidence_paths_deduplicates_and_includes_attestations(pack: Pack) -> None:
    log = next(f for f in pack.findings if f.rule_id == "EU-LOG-001")
    assert evidence_paths(log) == ["scan/logging.json"]
    qms = next(f for f in pack.findings if f.rule_id == "EU-QMS-001")
    assert evidence_paths(qms) == ["docs/qms-manual.md"]


# ---------------------------------------------------------------- hosted provider


def test_hosted_narrative_call_records_usage_cost_and_filters_claims(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    content = (
        "Event logging is in place [EU-LOG-001](scan/logging.json). "
        "Invented claim [EU-ZZZ-999]. "
        "An uncited claim."
    )
    transport = RecordingTransport([fake_response(content, 200, 100)])
    settings = make_settings(tmp_path, usage_file=tmp_path / "usage.json")
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    narrator = HostedNarrator(settings, provider=provider, today=lambda: date(2026, 12, 17))
    result = narrator.generate(pack, bundle)
    assert result.mode == "hosted"
    assert result.model == "test-model"
    assert result.error is None
    assert result.text == "Event logging is in place [EU-LOG-001](scan/logging.json)."
    assert result.report is not None
    assert result.report.hallucinated_rule_ids == ["EU-ZZZ-999"]
    assert len(result.report.dropped_claims) == 2
    assert result.usage == LlmUsage(
        input_tokens=200,
        output_tokens=100,
        requests=1,
        model="test-model",
        cost_usd=0.0004,
    )
    assert transport.calls[0]["url"] == "https://llm.example/v1/chat/completions"
    assert transport.calls[0]["headers"]["Authorization"] == "Bearer sk-secret-value"
    assert transport.calls[0]["payload"]["model"] == "test-model"
    assert transport.calls[0]["payload"]["temperature"] == 0
    assert transport.calls[0]["timeout"] == 20.0
    assert (tmp_path / "usage.json").read_text(
        encoding="utf-8"
    ) == '{"date": "2026-12-17", "total_tokens": 300}'


def test_hosted_narrative_accumulates_daily_usage(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    transport = RecordingTransport(
        [
            fake_response("Valid claim [EU-LOG-001](scan/logging.json).", 10, 5),
            fake_response("Valid claim [EU-LOG-001](scan/logging.json).", 10, 5),
        ]
    )
    settings = make_settings(tmp_path, usage_file=tmp_path / "usage.json")
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    narrator = HostedNarrator(settings, provider=provider, today=lambda: date(2026, 12, 17))
    narrator.generate(pack, bundle)
    narrator.generate(pack, bundle)
    stored = json.loads((tmp_path / "usage.json").read_text(encoding="utf-8"))
    assert stored == {"date": "2026-12-17", "total_tokens": 30}
    assert [call["url"] for call in transport.calls] == [
        "https://llm.example/v1/chat/completions"
    ] * 2


def test_hosted_narrative_handles_missing_usage_with_estimates(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    transport = RecordingTransport(
        [fake_response("Valid claim [EU-LOG-001](scan/logging.json).", None, None)]
    )
    settings = make_settings(tmp_path)
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    result = HostedNarrator(settings, provider=provider).generate(pack, bundle)
    assert result.mode == "hosted"
    assert result.usage.input_tokens > 100
    assert result.usage.output_tokens > 0
    assert result.usage.cost_usd > 0


def test_hosted_narrative_rejects_malformed_provider_payload(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    transport = RecordingTransport([{"unexpected": True}])
    settings = make_settings(tmp_path)
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    result = HostedNarrator(settings, provider=provider).generate(pack, bundle)
    assert result.mode == "unavailable"
    assert result.text == ""
    assert result.error is not None and "missing choices" in result.error
    assert result.usage.requests == 1

    bad_usage = RecordingTransport([fake_response("Text [EU-LOG-001].", "bad", "bad")])
    provider2 = OpenAICompatibleProvider(settings, transport=bad_usage, sleep=lambda _s: None)
    result2 = HostedNarrator(settings, provider=provider2).generate(pack, bundle)
    assert result2.mode == "hosted"
    assert result2.usage.input_tokens > 0


def test_hosted_narrative_retries_retryable_failures_then_succeeds(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    transport = RecordingTransport(
        [
            ProviderError("provider request failed: TimeoutError", retryable=True),
            fake_response("Valid claim [EU-LOG-001](scan/logging.json).", 10, 5),
        ]
    )
    settings = make_settings(tmp_path, max_retries=2)
    sleeper_calls: list[float] = []
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=sleeper_calls.append)
    result = HostedNarrator(settings, provider=provider).generate(pack, bundle)
    assert result.mode == "hosted"
    assert result.usage.requests == 2
    assert sleeper_calls == [0.5]
    assert len(transport.calls) == 2


def test_hosted_narrative_returns_unavailable_after_exhausted_retries(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    transport = RecordingTransport(
        [
            ProviderError("provider request failed: TimeoutError", retryable=True),
            ProviderError("provider request failed: TimeoutError", retryable=True),
        ]
    )
    settings = make_settings(tmp_path, max_retries=1, api_key="sk-secret-value")
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    result = HostedNarrator(settings, provider=provider).generate(pack, bundle)
    assert result.mode == "unavailable"
    assert result.text == ""
    assert result.error is not None and "provider request failed" in result.error
    assert "sk-secret-value" not in result.error
    assert result.usage.requests == 2
    assert result.usage.model == "test-model"
    assert len(transport.calls) == 2


def test_hosted_narrative_does_not_retry_non_retryable_error(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    transport = RecordingTransport([ProviderError("provider returned HTTP 401", retryable=False)])
    settings = make_settings(tmp_path, max_retries=3)
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    result = HostedNarrator(settings, provider=provider).generate(pack, bundle)
    assert result.mode == "unavailable"
    assert result.error == "provider returned HTTP 401"
    assert len(transport.calls) == 1


def test_hosted_narrative_enforces_per_run_budget(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    transport = RecordingTransport([])
    settings = make_settings(tmp_path, max_tokens_per_run=50, max_output_tokens=10)
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    result = HostedNarrator(settings, provider=provider).generate(pack, bundle)
    assert result.mode == "unavailable"
    assert result.text == ""
    assert result.error is not None and result.error.startswith("run token budget exceeded")
    assert transport.calls == []
    assert result.usage.requests == 0


def test_hosted_narrative_enforces_daily_budget(tmp_path: Path, pack: Pack, bundle: Bundle) -> None:
    messages = build_messages(pack)
    estimated = sum(max(1, len(m.get("content", "")) // 4 + 1) for m in messages)
    usage_file = tmp_path / "usage.json"
    usage_file.write_text(json.dumps({"date": "2026-12-17", "total_tokens": 20}), encoding="utf-8")
    settings = make_settings(
        tmp_path,
        max_tokens_per_day=estimated + 100 + 5,
        max_tokens_per_run=estimated + 1000,
        max_output_tokens=100,
        usage_file=usage_file,
    )
    transport = RecordingTransport([])
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    result = HostedNarrator(settings, provider=provider, today=lambda: date(2026, 12, 17)).generate(
        pack, bundle
    )
    assert result.mode == "unavailable"
    assert result.error is not None and result.error.startswith("daily token budget exceeded")
    assert transport.calls == []


def test_usage_file_stale_or_corrupt_and_save_creates_parent(
    tmp_path: Path, pack: Pack, bundle: Bundle
) -> None:
    usage_file = tmp_path / "nested" / "usage.json"
    settings = make_settings(tmp_path, usage_file=usage_file)
    transport = RecordingTransport([fake_response("Valid [EU-LOG-001](scan/logging.json).", 10, 5)])
    provider = OpenAICompatibleProvider(settings, transport=transport, sleep=lambda _s: None)
    result = HostedNarrator(settings, provider=provider, today=lambda: date(2026, 12, 17)).generate(
        pack, bundle
    )
    assert result.mode == "hosted"
    assert json.loads(usage_file.read_text(encoding="utf-8"))["total_tokens"] == 15
    usage_file.write_text("{not json", encoding="utf-8")
    transport2 = RecordingTransport(
        [fake_response("Valid [EU-LOG-001](scan/logging.json).", 10, 5)]
    )
    provider2 = OpenAICompatibleProvider(settings, transport=transport2, sleep=lambda _s: None)
    result2 = HostedNarrator(
        settings, provider=provider2, today=lambda: date(2026, 12, 17)
    ).generate(pack, bundle)
    assert result2.mode == "hosted"
    usage_file.write_text(
        json.dumps({"date": "2026-12-17", "total_tokens": "bad"}), encoding="utf-8"
    )
    transport3 = RecordingTransport(
        [fake_response("Valid [EU-LOG-001](scan/logging.json).", 10, 5)]
    )
    provider3 = OpenAICompatibleProvider(settings, transport=transport3, sleep=lambda _s: None)
    result3 = HostedNarrator(
        settings, provider=provider3, today=lambda: date(2026, 12, 17)
    ).generate(pack, bundle)
    assert result3.mode == "hosted"


# ---------------------------------------------------------------- settings and transport


def test_settings_from_env_and_factory() -> None:
    base = {
        "LLM_BASE_URL": "https://llm.example/v1/",
        "LLM_MODEL": "m1",
        "LLM_API_KEY": "sk-secret-value",
    }
    assert llm_enabled(base) is False
    assert isinstance(narrator_from_env(base), StubNarrator)
    assert llm_enabled({"LLM_ENABLED": "TRUE"}) is True
    assert llm_enabled({"LLM_ENABLED": "0"}) is False
    env = dict(
        base,
        LLM_ENABLED="true",
        LLM_TIMEOUT_S="5",
        LLM_MAX_TOKENS_PER_RUN="1200",
        LLM_MAX_RETRIES="1",
    )
    narrator = narrator_from_env(env)
    assert isinstance(narrator, HostedNarrator)
    assert narrator.settings.base_url == "https://llm.example/v1"
    assert narrator.settings.model == "m1"
    assert narrator.settings.timeout_s == 5.0
    assert narrator.settings.max_tokens_per_run == 1200
    assert narrator.settings.max_retries == 1
    assert "sk-secret-value" not in repr(narrator.settings)
    with pytest.raises(ValueError):
        narrator_from_env({"LLM_ENABLED": "true"})


def test_narrative_result_defaults() -> None:
    result = NarrativeResult(mode="stub")
    assert result.text == "" and result.error is None and result.usage.total_tokens == 0


def test_urllib_post_success_and_error_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def __init__(self, body: str):
            self._body = body

        def read(self) -> bytes:
            return self._body.encode()

        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

    captured: dict[str, Any] = {}

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> FakeResponse:
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["method"] = request.get_method()
        return FakeResponse('{"ok": true}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert _urllib_post("https://llm.example/v1/chat/completions", {}, {"a": 1}, 3.0) == {
        "ok": True
    }
    assert captured == {
        "url": "https://llm.example/v1/chat/completions",
        "timeout": 3.0,
        "method": "POST",
    }

    def raise_429(request: urllib.request.Request, timeout: float) -> FakeResponse:
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", raise_429)
    with pytest.raises(ProviderError) as exc_info:
        _urllib_post("https://x", {}, {}, 1.0)
    assert exc_info.value.retryable is True
    assert "HTTP 429" in str(exc_info.value)

    def raise_400(request: urllib.request.Request, timeout: float) -> FakeResponse:
        raise urllib.error.HTTPError(request.full_url, 400, "Bad", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", raise_400)
    with pytest.raises(ProviderError) as exc_info2:
        _urllib_post("https://x", {}, {}, 1.0)
    assert exc_info2.value.retryable is False

    def raise_timeout(request: urllib.request.Request, timeout: float) -> FakeResponse:
        raise TimeoutError("slow")

    monkeypatch.setattr(urllib.request, "urlopen", raise_timeout)
    with pytest.raises(ProviderError) as exc_info3:
        _urllib_post("https://x", {}, {}, 1.0)
    assert exc_info3.value.retryable is True
    assert "TimeoutError" in str(exc_info3.value)

    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout: FakeResponse("not json")
    )
    with pytest.raises(ProviderError) as exc_info4:
        _urllib_post("https://x", {}, {}, 1.0)
    assert exc_info4.value.retryable is False
    assert "invalid JSON" in str(exc_info4.value)

    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: FakeResponse("[1, 2]"))
    with pytest.raises(ProviderError) as exc_info5:
        _urllib_post("https://x", {}, {}, 1.0)
    assert "non-object" in str(exc_info5.value)


def test_urllib_post_rejects_non_http_schemes(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("urlopen must not be called for unsupported schemes")

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(ProviderError) as exc_info:
        _urllib_post("file:///etc/passwd", {}, {}, 1.0)
    assert "http or https" in str(exc_info.value)
    assert exc_info.value.retryable is False
