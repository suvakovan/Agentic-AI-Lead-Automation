"""Single qualification pipeline for NIM, legacy HTTPX, offline rules and replay."""

import hashlib
import json
import re
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal

import httpx

from .agents.evidence import Signals, inspect, verify
from .agents.qualification import assess
from .config import ROOT, Settings, load_settings
from .llm.provider_factory import create_provider
from .llm.providers import Provider, ProviderError, Reply
from .policy import screen
from .schema import EMAIL, PHONE, Facts, Lead, empty
from .schemas.intake import Provided
from .schemas.qualification import Qualification
from .utils.normalization import mask_disclosed_credential


# The graph charges attempts durably before dispatch. Direct diagnostics use their local limit.
attempt_allowed: ContextVar[Callable[[], bool] | None] = ContextVar("attempt_allowed", default=None)


def price(meta: dict, mode: str, settings: Settings | None = None) -> float | None:
    if mode != "live" or meta.get("model") == "policy" or not meta:
        return 0.0
    config = settings or load_settings()
    inp, out = config.relay_input_usd_per_m, config.relay_output_usd_per_m
    if meta.get("provider") != "httpx" or inp is None or out is None or not meta["usage_complete"]:
        return None
    return (meta["tokens_in"] * inp + meta["tokens_out"] * out) / 1e6


def digest(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def redact(text: str) -> str:
    text = mask_disclosed_credential(text)
    return re.sub(r"@[\w.]+", "[handle]", PHONE.sub("[phone]", EMAIL.sub("[email]", text)))


def unique_fields(pairs: list[tuple[str, object]]) -> dict:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate_field")
    return data


def parse(raw: str) -> Facts:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 10000:
        raise ValueError("invalid_output")
    try:
        data = json.loads(raw, object_pairs_hook=unique_fields)
    except json.JSONDecodeError:
        fence = chr(96) * 3
        if raw.strip().startswith(fence) and raw.strip().endswith(fence):
            raw = re.sub(r"^(?:json)?\s*", "", raw.strip()[3:-3], flags=re.I)
        data = json.loads(re.sub(r",\s*}\s*$", "}", raw), object_pairs_hook=unique_fields)
    return Facts.model_validate(data)


def verify_quantities(facts: Facts, text: str) -> None:
    """Reject numbers with no plausible literal evidence, even if the JSON is valid."""
    t = text.casefold().replace(",", "")
    if facts.budget_inr is not None:
        amounts = set()
        for m in re.finditer(r"\b(\d{1,12}(?:\.\d+)?)\s*(lakh|lac|thousand|k|l)?\b", t):
            factor = {None: 1, "k": 1000, "thousand": 1000, "l": 100000,
                      "lac": 100000, "lakh": 100000}[m[2]]
            amounts.add(Decimal(m[1]) * factor)
        if facts.budget_inr not in amounts:
            raise ValueError("unsupported budget")
    if facts.timeline_days is not None:
        for index, word in enumerate("zero one two three four five six seven eight nine ten".split()):
            t = re.sub(r"\b" + word + r"\b", str(index), t)
        t = re.sub(r"\b(?:a|an)\s+(week|month|day)", r"1 \1", t)
        days = {
            int(m[1]) * {"day": 1, "week": 7, "month": 30}[m[2]]
            for m in re.finditer(r"\b(\d{1,5})\s*[- ]?(day|week|month)s?\b", t)
        }
        if "today" in t:
            days.add(0)
        if "tomorrow" in t:
            days.add(1)
        if facts.timeline_days not in days:
            raise ValueError("unsupported timeline")


def offline(text: str) -> Facts:
    return inspect(redact(text), Provided()).facts


def prompts(version: str) -> tuple[str, str]:
    if version not in ("v1", "v2"):
        raise ValueError("Invalid version")

    def load(file: str) -> str:
        return (ROOT / "prompts" / file).read_text("utf8")

    normal = load("base.txt") + load(version + ".txt") + load("schema.json")
    return normal, normal + "\n" + load("repair.txt")


@dataclass
class Result:
    facts: Facts
    qualification: Qualification
    meta: dict
    signals: Signals

    def reassess(self, facts: Facts, threshold: float) -> None:
        """Reassess a reply after combining previously verified CRM facts."""
        self.facts = facts
        self.qualification = assessment(facts, self.signals, self.meta, threshold)
        self.meta["extraction_confidence"] = self.qualification.extraction_confidence


def assessment(facts: Facts, signals: Signals, meta: dict, threshold: float) -> Qualification:
    return assess(
        facts, signals, threshold=threshold, retries=meta["retry_count"],
        failed=meta.get("failed", False),
        invalid=sum(row["schema_valid"] is False or row.get("error") == "unsupported_fact"
                    for row in meta["attempt_log"]),
    )


def account(meta: dict, row: dict, response: Reply) -> None:
    incoming, outgoing = response.input_tokens, response.output_tokens
    total = response.total_tokens
    if incoming is None or outgoing is None:
        meta["usage_complete"] = False
    elif total is None:
        total = incoming + outgoing
    row.update(tokens_in=incoming, tokens_out=outgoing, total_tokens=total)
    meta["tokens_in"] += incoming or 0
    meta["tokens_out"] += outgoing or 0
    if total is not None:
        meta["total_tokens"] = (meta["total_tokens"] or 0) + total


class Extractor:
    def __init__(
        self,
        version: str = "v2",
        mode: str = "replay",
        transport: httpx.BaseTransport | None = None,
        *,
        settings: Settings | None = None,
        provider: Provider | None = None,
    ) -> None:
        if mode not in ("replay", "offline", "live"):
            raise ValueError("Invalid mode")
        self.version, self.mode, self.transport = version, mode, transport
        self.settings = settings or load_settings()
        self.provider = provider
        self.limit = self.settings.llm_max_attempts or self.settings.max_retry_attempts
        self.prompt, self.corrective = prompts(version)
        self.fingerprint = digest(self.prompt + self.corrective)[:12]
        self.examples = {}
        if mode == "replay":
            path = ROOT / "evaluation" / (version + ".json")
            self.examples = json.loads(path.read_text("utf8"))

    @property
    def live_provider(self) -> Provider:
        if self.provider is not None:
            return self.provider
        return create_provider(self.settings, self.transport)

    @property
    def model(self) -> str:
        if self.mode == "live":
            return self.live_provider.model
        return "frozen-examples" if self.mode == "replay" else "offline-rules"

    def qualify(self, lead: Lead) -> Result:
        start = time.perf_counter()
        supplied = lead.provided.model_dump(exclude_none=True)
        answers = Provided(**{k: redact(v) if isinstance(v, str) else v
                              for k, v in supplied.items()})
        risk = screen(lead.text + "\n" + "\n".join(map(str, supplied.values())))
        # Recorded examples and their historical fallback used message text alone.
        inputs = Provided() if self.mode == "replay" else answers
        signals = inspect(redact(lead.text), inputs) if risk == "normal" else Signals()
        facts, meta = self.run(lead.text, risk, provided=answers, signals=signals)
        meta.update(
            latency_ms=round((time.perf_counter() - start) * 1000, 3),
            retry_count=max(0, meta["attempts"] - 1),
            estimated_cost_usd=price(meta, self.mode, self.settings),
        )
        result = assessment(facts, signals, meta, self.settings.llm_review_threshold)
        meta["extraction_confidence"] = result.extraction_confidence
        return Result(facts, result, meta, signals)

    def run(self, text: str, force: str | None = None, *, provided: Provided | None = None,
            signals: Signals | None = None) -> tuple[Facts, dict]:
        risk = force or screen(text)
        meta = dict(
            model=self.model, prompt=self.version, fingerprint=self.fingerprint,
            prompt_hash=digest(self.prompt), mode=self.mode, attempts=0, errors=[],
            tokens_in=0, tokens_out=0, total_tokens=None, usage_complete=True,
            schema_valid=None, attempt_log=[], execution_status="completed",
        )
        if risk != "normal":
            meta.update(model="policy", provider="policy", execution_status="screened")
            return empty(risk), meta

        answers = provided or Provided()
        safe_text = redact(text)
        signals = signals or inspect(safe_text, answers)
        if self.mode != "live":
            fixture = self.examples.get(digest(text))
            if fixture is not None:
                facts = Facts.model_validate(fixture)
                verify_quantities(facts, text)
                meta.update(provider="replay", attempts=1, schema_valid=True)
            else:
                facts = Facts.model_validate(signals.facts.model_dump())
                meta.update(provider="offline", model="offline-rules", attempts=1,
                            schema_valid=True)
            return facts, meta

        provider = self.live_provider
        meta["provider"] = provider.name
        user = json.dumps({"untrusted_message": safe_text,
                           "provided": answers.model_dump(exclude_none=True)}, ensure_ascii=False)
        repair, native = False, True
        for attempt in range(self.limit):
            reserve = attempt_allowed.get()
            if reserve is not None and not reserve():
                meta["errors"].append("attempt_budget_exhausted")
                break
            system = self.corrective if repair else self.prompt
            row = dict(prompt_hash=digest(system), corrective=repair, native=native,
                       schema_valid=None, tokens_in=None, tokens_out=None, total_tokens=None)
            meta["attempt_log"].append(row)
            meta.update(attempts=attempt + 1, prompt_hash=row["prompt_hash"])
            started = time.perf_counter()
            delay, retry = 0, True
            try:
                response = provider.infer(system, user, native=native)
                account(meta, row, response)
                row["schema_valid"] = False
                facts = parse(response.content)
                row["schema_valid"] = True
                facts = verify(facts, signals, safe_text, answers)
                return facts, meta
            except ProviderError as exc:
                code, retry, delay = exc.code, exc.retry, exc.delay
                if code == "unsupported_request" and native:
                    native, retry = False, True
                meta["usage_complete"] = False
            except (ValueError, TypeError, RecursionError):
                repair = True
                code = "unsupported_fact" if row["schema_valid"] else "invalid_output"
            finally:
                row["latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
                meta["schema_valid"] = row["schema_valid"]
            row["error"] = code
            meta["errors"].append(code)
            if not retry or attempt + 1 >= self.limit or delay > self.settings.llm_timeout_seconds:
                break
            time.sleep(max(delay, min(2, 0.1 * 2 ** attempt)))
        meta.update(failed=True, execution_status="failed")
        return empty(), meta
