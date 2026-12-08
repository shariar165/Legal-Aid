"""One LLM layer for every agent: Groq + OpenRouter (OpenAI-compatible), cache, retries, PII guard.

Modes (AIN_LLM_MODE):
  live   - call the provider (results cached on disk; cached answers are reused)
  replay - cache only; a miss is an error. Lets the demo run with no network.
  fake   - deterministic offline answers supplied by each agent (`fake=` callable). Used by tests.

Every outbound payload goes through pii.find_pii(); a hit blocks the call (PIILeakError).
OpenRouter calls ask providers not to retain/train on data (provider.data_collection = "deny").

Routing (ain/config.yaml): each role has a primary model, optional same-provider `fallbacks` (sent to
OpenRouter as `models: [...]` so it retries upstream 429s itself) and a `backup` on the other provider.
The backup is used when the primary provider has no key, is out of its daily free quota (a circuit
breaker skips it until the quota resets) or keeps failing. Fallback answers are marked in the trace.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import diskcache
import httpx

from ain import config
from ain.agents.pii import find_pii
from ain.models import OutboundCall

log = logging.getLogger(__name__)

RATE_WAIT_MIN_S = 1.0  # shorter pacing gaps are normal between calls: reporting them would flood the trace


def fake_pace() -> float:
    """AIN_FAKE_PACE=<seconds>: each fake answer waits this long, so a fake run unfolds like a slow live one. Off: 0."""
    try:
        return max(0.0, float(os.getenv("AIN_FAKE_PACE") or 0))
    except ValueError:
        return 0.0


class LLMError(RuntimeError):
    pass


class PIILeakError(LLMError):
    pass


class MalformedAnswer(LLMError):
    """The providers answered, but never with a usable JSON object. Each agent decides what that means for it: a job must
    survive it, while an outage (plain LLMError) still fails loudly rather than pass as a clean report."""


class QuotaHalt(LLMError):
    """An eval asked to stop once a provider's daily quota runs out, rather than let a backup model answer for it. A
    backup answer would be cached and reused on every later run, so the eval would quietly stop testing the real model."""


class _RouteFailed(LLMError):
    """This route cannot answer; try the next one. `reason` is the short why that a fallback answer carries."""

    reason = "unavailable"

    def __init__(self, message: str, reason: str | None = None) -> None:
        super().__init__(message)
        if reason:
            self.reason = reason


class _Malformed(_RouteFailed):
    """This route answered with something other than a JSON object, even after retries."""

    reason = "unusable answer"


class _Gone(_RouteFailed):
    """404: the provider does not serve this model (withdrawn, or no endpoint meets our data policy). Not a blip: the
    model is skipped for GONE_TTL_S instead of being asked again on every call."""

    reason = "model gone"


class _KeyRejected(_RouteFailed):
    """401 or 403: the provider refused our API key (revoked, expired or mistyped). The model is not gone: every model on
    that provider fails the same way until the key is replaced. The message never quotes the provider's reply, so
    nothing about the key can reach a log or a trace."""

    reason = "key rejected"


@dataclass
class _Timing:
    """Where one route's attempt at a call spent its time (spec 34.1). Filled by `_post`; read only for reporting."""

    wait_s: float = 0.0
    http_s: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    remaining_tokens: int | None = None

    def usage(self, payload: dict) -> None:
        u = payload.get("usage") if isinstance(payload, dict) else None
        if isinstance(u, dict):  # summed: an answer that was not JSON and was asked again still spent its tokens
            self.prompt_tokens += int(u.get("prompt_tokens") or 0)
            self.completion_tokens += int(u.get("completion_tokens") or 0)

    def remaining(self, raw: str | None) -> None:
        try:
            self.remaining_tokens = int(float(raw)) if raw is not None else self.remaining_tokens
        except ValueError:
            pass

    def spent(self) -> float:
        return self.wait_s + self.http_s


@dataclass(frozen=True)
class Route:
    prov: config.ProviderConfig
    model: str
    fallbacks: tuple[str, ...] = ()
    backup: bool = False  # on the role's other provider
    rerouted: bool = False  # not the configured primary (that one is gone): its answers are fallbacks


_cache: diskcache.Cache | None = None


def _get_cache() -> diskcache.Cache:
    global _cache
    if _cache is None:
        _cache = diskcache.Cache(str(config.CACHE_DIR / "llm"))
    return _cache


class _Pacer:
    """Sliding-window requests-per-minute limit, shared by every job in the process."""

    def __init__(self) -> None:
        self.slots: list[float] = []

    def slot(self, rpm: int) -> float:
        """Take the next slot and return how long to wait for it. Synchronous, so concurrent calls queue without a lock."""
        now = time.monotonic()
        self.slots = [s for s in self.slots if s > now - 60]
        slot = now
        if len(self.slots) >= rpm:
            slot = max(now, self.slots[-rpm] + 60)
        if self.slots:
            slot = max(slot, self.slots[-1])
        self.slots.append(slot)
        return max(0.0, slot - now)


def estimate_tokens(text: str) -> int:
    """Rough token count: ~4 chars per token for Latin text, ~2 for Bangla (it tokenizes into many more pieces)."""
    ascii_chars = sum(ch < "\x80" for ch in text)
    return ascii_chars // 4 + (len(text) - ascii_chars) // 2 + 1


class _TokenBucket:
    """Tokens-per-minute budget for one model (Groq's free tier: ~8k TPM per model), shared by every job.

    Reservations are synchronous, so concurrent calls queue up without a lock. The level may go negative: later
    callers then wait for the debt to refill. After each answer the level is re-synced from the provider's own
    `x-ratelimit-remaining-tokens` header, so a wrong estimate corrects itself."""

    def __init__(self, tpm: int) -> None:
        self.tpm = tpm
        self.level = float(tpm)
        self.at = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        self.level = min(self.tpm, self.level + (now - self.at) * self.tpm / 60)
        self.at = now

    def reserve(self, tokens: int) -> float:
        """Take `tokens` (capped at one minute's budget) and return how long to wait before sending."""
        self._refill()
        self.level -= min(tokens, self.tpm)
        return max(0.0, -self.level * 60 / self.tpm)

    def sync(self, remaining: str | None) -> None:
        try:
            left = float(remaining) if remaining is not None else None
        except ValueError:
            return
        if left is not None:
            self._refill()
            self.level = min(self.level, left)


_pacers: dict[str, _Pacer] = {}
_buckets: dict[tuple[str, str], _TokenBucket] = {}
_tripped: dict[str, float] = {}  # provider -> wall-clock time its daily quota resets
_gone: dict[tuple[str, str], float] = {}  # (provider, model) -> when to try it again
_picks: dict[str, tuple[str, str]] = {}  # role -> (provider, model) the seat health check chose to answer first
_pick_why: dict[str, str] = {}  # role -> why its configured model was passed over ("model gone", "key rejected")
GONE_TTL_S = 6 * 3600
_halt_on: set[str] = set()  # providers whose daily quota stops every new call (evals only: empty in the app)
_halted: list[str] = []


def _pacer(name: str) -> _Pacer:
    return _pacers.setdefault(name, _Pacer())


def _bucket(prov: config.ProviderConfig, model: str) -> _TokenBucket | None:
    if not prov.tpm:
        return None
    return _buckets.setdefault((prov.name, model), _TokenBucket(prov.tpm))


def is_tripped(name: str) -> bool:
    until = _tripped.get(name)
    if until is None:
        return False
    if time.time() >= until:
        _tripped.pop(name, None)
        return False
    return True


def trip(name: str, until: float | None = None) -> None:
    if until is None:
        tomorrow = datetime.now(UTC).date() + timedelta(days=1)
        until = datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=UTC).timestamp()
    _tripped[name] = until
    if name in _halt_on and not _halted:
        _halted.append(name)


def halt_on_quota(*providers: str) -> None:
    """Opt in, for an eval: once one of these providers is out of today's quota, no new call goes out on any route.
    Cached answers are still read, so a rerun the next day picks up where this one stopped."""
    _halt_on.update(providers)


def halted() -> str | None:
    """The provider whose quota stopped this process, if any."""
    return _halted[0] if _halted else None


def mark_gone(provider: str, model: str, ttl: float = GONE_TTL_S) -> None:
    _gone[(provider, model)] = time.time() + ttl


def is_gone(provider: str, model: str) -> bool:
    until = _gone.get((provider, model))
    if until is not None and time.time() >= until:
        _gone.pop((provider, model), None)
        return False
    return until is not None


def pick(role: str, provider: str, model: str, why: str | None = None) -> None:
    """The seat health check's choice for a role whose primary is gone or whose key was rejected: it answers first, ahead
    of the configured order. `why` goes on every fallback answer this pick gives."""
    _picks[role] = (provider, model)
    if why:
        _pick_why[role] = why


def plan(role: str) -> list[Route]:
    """The role's routes as they stand: gone models taken out, the health check's pick first, the rest in configured
    order. Models left of one configured route stay together, so OpenRouter still gets them as `models: [...]`."""
    configured = all_routes(role)
    flat = [(i, r, m) for i, r in enumerate(configured) for m in (r.model, *r.fallbacks) if not is_gone(r.prov.name, m)]
    chosen = _picks.get(role)
    if chosen:
        flat.sort(key=lambda x: (x[1].prov.name, x[2]) != chosen)  # stable: only the pick moves
    out: list[Route] = []
    for n, (i, r, m) in enumerate(flat):
        if n and flat[n - 1][0] == i and out[-1].prov is r.prov:
            out[-1] = Route(r.prov, out[-1].model, (*out[-1].fallbacks, m), r.backup, out[-1].rerouted)
        else:
            out.append(Route(r.prov, m, (), r.backup, rerouted=i == 0 and m != r.model))  # a backup is marked by `backup`
    return out


def reset_breakers() -> None:
    _tripped.clear()
    _gone.clear()
    _picks.clear()
    _pick_why.clear()
    _halt_on.clear()
    _halted.clear()
    _pacers.clear()
    _buckets.clear()


def _quota_reset(r: httpx.Response) -> float | None:
    """OpenRouter sends X-RateLimit-Reset in epoch milliseconds."""
    raw = r.headers.get("x-ratelimit-reset")
    try:
        return float(raw) / 1000 if raw else None
    except ValueError:
        return None


def dict_items(value: object, where: str) -> list[dict]:
    """The objects in a list from a model's answer. Models sometimes return strings where the schema says objects: each
    bad item is skipped with a warning, so one malformed answer can never kill a job."""
    if value is None:
        return []
    if not isinstance(value, list):
        log.warning("%s: expected a list, got %s; skipped", where, type(value).__name__)
        return []
    good = [x for x in value if isinstance(x, dict)]
    if len(good) != len(value):
        log.warning("%s: skipped %d of %d malformed item(s)", where, len(value) - len(good), len(value))
    return good


def str_items(value: object) -> list[str]:
    """The non-empty strings in a list from a model's answer; anything else (often unhashable) is dropped."""
    return [x for x in value if isinstance(x, str) and x.strip()] if isinstance(value, list) else []


def text_of(value: object, default: str = "") -> str:
    """A string field from a model's answer, or `default` when the model gave anything else."""
    return value if isinstance(value, str) and value.strip() else default


def parse_json(content: str) -> dict:
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", content, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def all_routes(role: str) -> list[Route]:
    """Every configured route for a role, in order, regardless of keys or breakers."""
    rc = config.role(role)
    out = [Route(config.provider(rc.provider), rc.model, rc.fallbacks)]
    if rc.backup:
        out.append(Route(config.provider(rc.backup.provider), rc.backup.model, rc.backup.fallbacks, backup=True))
    return out


class LLM:
    """Per-job client. Records every call for the privacy receipt and the trace."""

    def __init__(
        self, mode: str | None = None, on_call: Callable[[OutboundCall], None] | None = None,
        on_event: Callable[..., None] | None = None,
    ):
        self.mode = mode or config.llm_mode()
        self.calls: list[OutboundCall] = []
        self.blocked = 0
        self.json_retries = 0  # answers that were not valid JSON and had to be asked again
        self._on_call = on_call
        self._on_event = on_event  # (type, agent, message, **data): live trace events raised below an agent's own code
        self._sem = asyncio.Semaphore(6)
        self._per_model: dict[tuple[str, str], asyncio.Semaphore] = {}

    def routes(self, role: str) -> list[Route]:
        """Routes that can be called right now: the provider has a key and is not out of quota."""
        live = [r for r in plan(role) if r.prov.api_key and not is_tripped(r.prov.name)]
        if not live and self.mode == "live":
            primary = all_routes(role)[0]
            raise LLMError(f"No usable provider for role '{role}' ({primary.prov.key_env} missing or quota exhausted)")
        return live

    def resolve(self, role: str) -> tuple[config.ProviderConfig, str]:
        """The provider + model the next call for this role will try first."""
        live = self.routes(role)
        r = live[0] if live else all_routes(role)[0]
        return r.prov, r.model

    async def json(
        self,
        *,
        role: str,
        system: str,
        user: str,
        task: str,
        agent: str,
        fake: Callable[[], dict] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2500,
        info: dict | None = None,
    ) -> dict[str, Any]:
        """`info`, if given, is filled with the provider, model and fallback flag of the call that actually answered."""
        leaks = find_pii(system) + find_pii(user)
        if leaks:
            self.blocked += 1
            kinds = sorted({k for k, _ in leaks})
            raise PIILeakError(f"Blocked outbound call from {agent}: unredacted {', '.join(kinds)}")

        if self.mode == "fake":
            if fake is None:
                raise LLMError(f"No fake response for task {task}")
            self._record(info, OutboundCall(agent=agent, role=role, task=task, provider="fake", model="fake", chars=len(system) + len(user)))
            if pace := fake_pace():  # dev only: lets a browser check watch the live views fill in (spec 29 step 4.3)
                await asyncio.sleep(pace)
            return fake()

        chars = len(system) + len(user)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        cache = _get_cache()

        def key(r: Route) -> str:
            return hashlib.sha256(json.dumps([r.prov.name, r.model, messages, temperature, task], ensure_ascii=False).encode()).hexdigest()

        configured = all_routes(role)
        for r in [*configured, *(p for p in plan(role) if p not in configured)]:  # a rerouted answer is cached under its own model
            hit = cache.get(key(r))
            if hit is not None:
                data, used = _unwrap(hit, r.model)
                if not isinstance(data, dict):  # saved before answers were checked: ask again rather than crash on it
                    continue
                self._record(info, OutboundCall(agent=agent, role=role, task=task, provider=r.prov.name, model=used, chars=chars, cached=True, fallback=_is_fallback(r, used), fallback_reason=_fallback_why(role, r, used, None)))
                return data
        if self.mode == "replay":
            if fake is not None:
                self._record(info, OutboundCall(agent=agent, role=role, task=task, provider="fake", model="fake", chars=0))
                return fake()
            raise LLMError(f"replay mode: no cached answer for {agent}/{task}")

        routes = self.routes(role)
        errors: list[str] = []
        malformed = False
        failed: str | None = None  # why the first route that failed did: what a fallback answer says
        failover = 0.0  # time spent on routes that failed (spec 34.1)
        for i, r in enumerate(routes):
            t = _Timing()
            asked = time.monotonic()
            try:
                async with self._sem, self._model_slot(r):
                    t.wait_s += time.monotonic() - asked
                    data, used = await self._post(r, messages, temperature, max_tokens, last=i == len(routes) - 1, timing=t)
            except _RouteFailed as e:
                failover += time.monotonic() - asked
                if isinstance(e, _Gone):
                    mark_gone(r.prov.name, r.model)
                log.warning("%s: %s", agent, e)
                errors.append(str(e))
                malformed = malformed or isinstance(e, _Malformed)
                failed = failed or e.reason
                continue
            cache[key(r)] = {"__ain__": 1, "data": data, "model": used}
            self._record(info, OutboundCall(
                agent=agent, role=role, task=task, provider=r.prov.name, model=used, chars=chars, fallback=_is_fallback(r, used),
                fallback_reason=_fallback_why(role, r, used, failed), wait_s=round(t.wait_s, 3), http_s=round(t.http_s, 3),
                failover_s=round(failover, 3), prompt_tokens=t.prompt_tokens, completion_tokens=t.completion_tokens,
                remaining_tokens=t.remaining_tokens,
            ))
            return data
        raise (MalformedAnswer if malformed else LLMError)(f"{agent}: every route for role '{role}' failed: " + " | ".join(errors))

    def _model_slot(self, r: Route) -> asyncio.Semaphore | contextlib.nullcontext:
        if not r.prov.max_parallel:
            return contextlib.nullcontext()
        return self._per_model.setdefault((r.prov.name, r.model), asyncio.Semaphore(r.prov.max_parallel))

    def event(self, type_: str, agent: str | None = None, message: str = "", **data: Any) -> None:
        if self._on_event:
            self._on_event(type_, agent, message, **data)

    def _rate_wait(self, seconds: float, prov: config.ProviderConfig, model: str) -> None:
        """Announce one wait before it starts, so the UI can count it down; called once per wait, never per second."""
        if seconds >= RATE_WAIT_MIN_S:
            shown = round(seconds, 1)
            self.event("rate_wait", None, f"Waiting {shown:g} s for the {prov.name} rate limit ({model})", seconds=shown, provider=prov.name, model=model)

    def _record(self, info: dict | None, call: OutboundCall) -> None:
        if info is not None:
            info.update(provider=call.provider, model=call.model, fallback=call.fallback, fallback_reason=call.fallback_reason, cached=call.cached)
        self.calls.append(call)
        if self._on_call:
            self._on_call(call)

    async def _post(
        self, route: Route, messages: list, temperature: float, max_tokens: int, last: bool, timing: _Timing | None = None,
    ) -> tuple[dict, str]:
        prov, model = route.prov, route.model
        t = timing or _Timing()

        async def pause(seconds: float) -> None:  # every wait on this route, so the trace can say where the time went
            start = time.monotonic()
            await asyncio.sleep(seconds)
            t.wait_s += time.monotonic() - start
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max(max_tokens, prov.max_tokens_floor),
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {prov.api_key}"}
        if prov.name == "openrouter":
            if route.fallbacks:
                body["models"] = [model, *route.fallbacks]
            body["provider"] = {"data_collection": "deny"}
            headers.update({"HTTP-Referer": "https://github.com/ain-copilot", "X-Title": "Jukti"})
        if prov.reasoning:
            body["reasoning"] = prov.reasoning
        if prov.name == "groq" and model.startswith("qwen/"):
            body["reasoning_format"] = "hidden"
        if prov.name == "groq" and model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"

        where = f"{prov.name}/{model}"
        last_err: Exception | None = None
        bucket = _bucket(prov, model)
        # prompt + a typical answer; the provider's header corrects the level after the call
        need = sum(estimate_tokens(m["content"]) for m in messages) + min(body["max_tokens"], 1000)
        # with a backup route waiting, fail over fast instead of sitting out a long backoff
        attempts = 6 if last else 3
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
            for attempt in range(attempts):
                delay = _pacer(prov.name).slot(prov.rpm)
                if bucket:
                    delay = max(delay, bucket.reserve(need))  # the two clocks run together: the longer one decides
                if delay > 0:
                    self._rate_wait(delay, prov, model)
                    await pause(delay)
                # here, just before sending, and not in json(): calls queued behind a semaphore or a pacing wait when the
                # quota ran out must not go out either, and a backup route is tried only after the primary failed
                if _halted:
                    raise QuotaHalt(f"{_halted[0]}'s daily quota is used up: stopping rather than answering on {where}")
                sent = time.monotonic()
                try:
                    r = await client.post(f"{prov.base_url}/chat/completions", json=body, headers=headers)
                except httpx.TransportError as e:
                    t.http_s += time.monotonic() - sent
                    last_err = e
                    await pause(min(20, 2 ** attempt))
                    continue
                t.http_s += time.monotonic() - sent
                t.remaining(r.headers.get("x-ratelimit-remaining-tokens"))
                if bucket:
                    bucket.sync(r.headers.get("x-ratelimit-remaining-tokens"))
                if r.status_code == 413:
                    # one request bigger than this model's whole per-minute token budget: it can never pass here
                    raise _RouteFailed(f"{where}: request too large for the per-minute token limit: {r.text[:200]}")
                if r.status_code == 429 and "per-day" in r.text:
                    trip(prov.name, _quota_reset(r))
                    raise _RouteFailed(f"{where}: daily free quota exhausted", "daily quota used up")
                if r.status_code == 429 and "per day" in r.text:
                    # one model's daily token/request limit (Groq: "tokens per day (TPD)"); its siblings still work
                    raise _RouteFailed(f"{where}: daily limit for this model reached", "daily limit reached")
                if r.status_code == 429 or r.status_code >= 500:
                    wait = float(r.headers.get("retry-after") or 0) or min(30, 2 ** attempt)
                    last_err = LLMError(f"{r.status_code}: {r.text[:200]}")
                    if wait > 60 and not last:
                        raise _RouteFailed(f"{where}: rate limited for {wait:.0f}s", "rate limited")
                    if r.status_code == 429 or r.headers.get("retry-after"):
                        self._rate_wait(wait, prov, model)
                    await pause(wait)
                    continue
                if r.status_code == 400 and "response_format" in body and "json" in r.text.lower():
                    body.pop("response_format")  # some models reject json mode; prompt still demands JSON
                    continue
                if r.status_code == 404:
                    raise _Gone(f"{where}: {r.status_code} {r.text[:200]}")
                if r.status_code in (401, 403):
                    raise _KeyRejected(f"{where}: {prov.name} key rejected ({r.status_code})")  # never the reply body
                if r.status_code >= 400:
                    # no endpoint for our data policy, a bad request: this route cannot answer
                    raise _RouteFailed(f"{where}: {r.status_code} {r.text[:200]}", f"error {r.status_code}")
                payload = r.json()
                t.usage(payload)
                content = (payload.get("choices") or [{}])[0].get("message", {}).get("content") or ""
                used = payload.get("model") or model
                if not content.strip():
                    raise _Malformed(f"{where}: empty answer (reasoning used up the token budget)")
                try:
                    data = parse_json(content)
                    if not isinstance(data, dict):
                        raise ValueError(f"expected a JSON object, got {type(data).__name__}")
                    return data, used
                except ValueError as e:  # includes json.JSONDecodeError
                    self.json_retries += 1
                    last_err = e
                    await pause(min(20, 2 ** attempt))
        raise (_Malformed if isinstance(last_err, ValueError) else _RouteFailed)(f"{where} failed after retries: {last_err}")


def _unwrap(hit: Any, model: str) -> tuple[dict, str]:
    """Cache entries written before routing was added are the bare answer dict."""
    if isinstance(hit, dict) and hit.get("__ain__") == 1:
        return hit["data"], hit.get("model") or model
    return hit, model


def _fallback_why(role: str, route: Route, used: str, failed: str | None) -> str | None:
    """Why a fallback answered: the first route that failed on this call, else the seat health check's reason for
    putting this model first. None when it was not a fallback, or when OpenRouter's own `models` list switched."""
    if not _is_fallback(route, used):
        return None
    if failed:
        return failed
    if _picks.get(role) == (route.prov.name, route.model):
        return _pick_why.get(role)
    return None


def _is_fallback(route: Route, used: str) -> bool:
    # openrouter/free always answers with some concrete free model; that is routing, not a fallback
    return route.backup or route.rerouted or (used != route.model and route.model != "openrouter/free")
