"""Narrative generation for evidence packs.

Two narrators share one result contract:

- ``StubNarrator`` is deterministic, offline and used by default tests and CI. It writes one
  sentence per finding, each carrying a valid ``[RULE-ID]`` citation and, when evidence exists,
  the evidence path owned by that finding.
- ``HostedNarrator`` calls any OpenAI-compatible chat-completions endpoint over HTTP (standard
  library only). Live mode is opt-in via ``LLM_ENABLED``; api keys come from the environment and
  never appear in results or errors. Per-run and per-day token budgets are checked before the
  call, usage and estimated USD cost are recorded, and every returned claim is passed through
  ``validate_claims`` before rendering. Provider failures return ``mode="unavailable"`` with an
  empty narrative so the deterministic evidence pack is still delivered.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from .citations import CitationReport, validate_claims
from .evidence import Bundle
from .models import Finding, Pack, Status

ChatMessage = dict[str, str]
Transport = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]

SYSTEM_PROMPT = (
    "You write compliance evidence narratives. Write one short sentence per obligation. "
    "Every sentence must end with a citation of the form [RULE-ID] or [RULE-ID](evidence/path) "
    "using only the rule ids and evidence_paths supplied. Never invent a rule id or path. State "
    "missing evidence as missing. Never call the system compliant. Do not add uncited sentences."
)


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False, attempts: int = 1):
        super().__init__(message)
        self.retryable = retryable
        self.attempts = attempts


class HostedSettings(BaseModel):
    base_url: str
    model: str
    api_key: str = Field(default="", repr=False)
    timeout_s: float = 20.0
    max_retries: int = 2
    max_output_tokens: int = 1200
    max_tokens_per_run: int = 6000
    max_tokens_per_day: int = 30000
    price_input_usd_per_1m: float = 0.0
    price_output_usd_per_1m: float = 0.0
    usage_file: Path = Path("build/llm_usage.json")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> HostedSettings:
        source = os.environ if env is None else env
        base_url = source.get("LLM_BASE_URL", "").strip().rstrip("/")
        model = source.get("LLM_MODEL", "").strip()
        if not base_url or not model:
            raise ValueError("LLM_BASE_URL and LLM_MODEL are required for hosted narration")
        return cls(
            base_url=base_url,
            model=model,
            api_key=source.get("LLM_API_KEY", ""),
            timeout_s=float(source.get("LLM_TIMEOUT_S", "20")),
            max_retries=int(source.get("LLM_MAX_RETRIES", "2")),
            max_output_tokens=int(source.get("LLM_MAX_OUTPUT_TOKENS", "1200")),
            max_tokens_per_run=int(source.get("LLM_MAX_TOKENS_PER_RUN", "6000")),
            max_tokens_per_day=int(source.get("LLM_MAX_TOKENS_PER_DAY", "30000")),
            price_input_usd_per_1m=float(source.get("LLM_PRICE_INPUT_USD_PER_1M", "0")),
            price_output_usd_per_1m=float(source.get("LLM_PRICE_OUTPUT_USD_PER_1M", "0")),
            usage_file=Path(source.get("LLM_USAGE_FILE", "build/llm_usage.json")),
        )


def llm_enabled(env: Mapping[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    return source.get("LLM_ENABLED", "0").strip().lower() in {"1", "true", "yes", "on"}


class LlmUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    requests: int = 0
    model: str = ""
    cost_usd: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class NarrativeResult(BaseModel):
    mode: Literal["stub", "hosted", "unavailable"]
    text: str = ""
    report: CitationReport | None = None
    usage: LlmUsage = Field(default_factory=LlmUsage)
    model: str | None = None
    error: str | None = None


class ProviderResponse(BaseModel):
    content: str
    input_tokens: int
    output_tokens: int
    attempts: int = 1


def evidence_paths(finding: Finding) -> list[str]:
    paths: list[str] = []
    for criterion in finding.criteria:
        for evidence in criterion.evidence:
            if evidence not in paths:
                paths.append(evidence)
    for attestation in finding.attestations:
        if attestation.path not in paths:
            paths.append(attestation.path)
    return paths


def stub_narrative(pack: Pack) -> str:
    """Deterministic one-sentence-per-finding narrative that always cites valid evidence."""
    sentences: list[str] = []
    for finding in pack.findings:
        paths = evidence_paths(finding)
        citation = f"[{finding.rule_id}]({paths[0]})" if paths else f"[{finding.rule_id}]"
        title = " ".join(finding.title.split())
        if finding.status is Status.PROVEN_BY_SCAN:
            sentences.append(f"{title}: machine checks passed {citation}.")
        elif finding.status is Status.ATTESTED_BY_DOCUMENT:
            sentences.append(f"{title}: signed evidence verified {citation}.")
        elif finding.status is Status.GAP:
            sentences.append(f"{title}: a machine check failed {citation}.")
        elif finding.status is Status.MISSING:
            sentences.append(f"{title}: evidence is missing {citation}.")
        else:
            sentences.append(f"{title}: not applicable in this scope {citation}.")
    return " ".join(sentences)


def build_messages(pack: Pack) -> list[ChatMessage]:
    obligations = []
    for finding in pack.findings:
        obligations.append(
            {
                "rule_id": finding.rule_id,
                "provision": finding.provision,
                "status": finding.status.value,
                "title": finding.title,
                "requirement": " ".join(finding.requirement.split())[:280],
                "evidence_paths": evidence_paths(finding)[:6],
            }
        )
    payload = {
        "client": pack.client,
        "system": pack.system_name,
        "as_of": pack.as_of,
        "obligations": obligations,
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4 + 1)


def _estimate_messages_tokens(messages: list[ChatMessage]) -> int:
    return sum(_estimate_tokens(message.get("content", "")) for message in messages)


def _load_usage(path: Path, day: str) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return 0
    if not isinstance(data, dict) or data.get("date") != day:
        return 0
    try:
        return int(data.get("total_tokens", 0))
    except (TypeError, ValueError):
        return 0


def _save_usage(path: Path, day: str, total_tokens: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": day, "total_tokens": total_tokens}), encoding="utf-8")


def _urllib_post(
    url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float
) -> dict[str, Any]:
    parsed_url = urlparse(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ProviderError("provider URL must use http or https", retryable=False)
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        # scheme and netloc are restricted to http/https above
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        retryable = exc.code == 429 or exc.code >= 500
        raise ProviderError(f"provider returned HTTP {exc.code}", retryable=retryable) from None
    except (TimeoutError, OSError) as exc:
        raise ProviderError(
            f"provider request failed: {type(exc).__name__}", retryable=True
        ) from None
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        raise ProviderError("provider returned invalid JSON", retryable=False) from None
    if not isinstance(parsed, dict):
        raise ProviderError("provider returned a non-object JSON body", retryable=False)
    return parsed


class OpenAICompatibleProvider:
    def __init__(
        self,
        settings: HostedSettings,
        *,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings
        self._transport = transport or _urllib_post
        self._sleep = sleep

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ProviderResponse:
        url = f"{self.settings.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        payload = {
            "model": self.settings.model,
            "messages": messages,
            "max_tokens": max_output_tokens,
            "temperature": 0,
        }
        attempts = self.settings.max_retries + 1
        for attempt in range(attempts):
            try:
                response = self._transport(url, headers, payload, self.settings.timeout_s)
                return self._parse(response, messages, attempt + 1)
            except ProviderError as exc:
                if not exc.retryable or attempt + 1 >= attempts:
                    raise ProviderError(
                        str(exc), retryable=exc.retryable, attempts=attempt + 1
                    ) from None
                self._sleep(min(4.0, 0.5 * (2**attempt)))
        raise ProviderError("provider call failed", attempts=attempts)

    def _parse(
        self, response: dict[str, Any], messages: list[ChatMessage], attempt: int
    ) -> ProviderResponse:
        try:
            content = response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError(
                "provider response missing choices[0].message.content",
                attempts=attempt,
            ) from None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("provider returned empty content", attempts=attempt)
        usage = response.get("usage")
        if not isinstance(usage, dict):
            usage = {}
        try:
            input_tokens = int(usage.get("prompt_tokens", 0) or 0)
            output_tokens = int(usage.get("completion_tokens", 0) or 0)
        except (TypeError, ValueError):
            input_tokens, output_tokens = 0, 0
        if input_tokens <= 0:
            input_tokens = _estimate_messages_tokens(messages)
        if output_tokens <= 0:
            output_tokens = _estimate_tokens(content)
        return ProviderResponse(
            content=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            attempts=attempt,
        )


class StubNarrator:
    """Offline, deterministic narrator used by default tests and CI."""

    def generate(self, pack: Pack, bundle: Bundle) -> NarrativeResult:
        raw = stub_narrative(pack)
        report = validate_claims(raw, pack, bundle)
        if report.dropped_claims:
            return NarrativeResult(
                mode="unavailable",
                text=report.render(),
                report=report,
                error="stub narrative failed citation validation",
            )
        return NarrativeResult(mode="stub", text=report.render(), report=report)


class HostedNarrator:
    """Narrative through a hosted OpenAI-compatible endpoint with budget guards."""

    def __init__(
        self,
        settings: HostedSettings,
        *,
        provider: OpenAICompatibleProvider | None = None,
        today: Callable[[], date] = date.today,
    ):
        self.settings = settings
        self.provider = provider or OpenAICompatibleProvider(settings)
        self._today = today

    def generate(self, pack: Pack, bundle: Bundle) -> NarrativeResult:
        messages = build_messages(pack)
        planned = _estimate_messages_tokens(messages) + self.settings.max_output_tokens
        if planned > self.settings.max_tokens_per_run:
            return NarrativeResult(
                mode="unavailable",
                model=self.settings.model,
                error=(
                    f"run token budget exceeded: planned {planned} > "
                    f"{self.settings.max_tokens_per_run}"
                ),
            )
        day = self._today().isoformat()
        used_today = _load_usage(self.settings.usage_file, day)
        if used_today + planned > self.settings.max_tokens_per_day:
            return NarrativeResult(
                mode="unavailable",
                model=self.settings.model,
                error=(
                    f"daily token budget exceeded: used {used_today} + planned {planned} > "
                    f"{self.settings.max_tokens_per_day}"
                ),
            )
        try:
            response = self.provider.complete(messages, self.settings.max_output_tokens)
        except ProviderError as exc:
            return NarrativeResult(
                mode="unavailable",
                model=self.settings.model,
                error=str(exc),
                usage=LlmUsage(requests=exc.attempts, model=self.settings.model),
            )
        _save_usage(
            self.settings.usage_file,
            day,
            used_today + response.input_tokens + response.output_tokens,
        )
        cost = (
            response.input_tokens * self.settings.price_input_usd_per_1m
            + response.output_tokens * self.settings.price_output_usd_per_1m
        ) / 1_000_000
        usage = LlmUsage(
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            requests=response.attempts,
            model=self.settings.model,
            cost_usd=round(cost, 6),
        )
        report = validate_claims(response.content, pack, bundle)
        return NarrativeResult(
            mode="hosted",
            text=report.render(),
            report=report,
            usage=usage,
            model=self.settings.model,
        )


def narrator_from_env(
    env: Mapping[str, str] | None = None,
) -> StubNarrator | HostedNarrator:
    if llm_enabled(env):
        return HostedNarrator(HostedSettings.from_env(env))
    return StubNarrator()
