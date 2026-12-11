"""Spec 34.3b: `replay_only` models. A seat's warmed answers from a model it no longer calls still replay, labelled
"recorded", never "backup"; the model itself is never planned or called, and one seat's recorded answer never answers
another seat's lookup.

No network: httpx is served by a MockTransport, as in test_llm_routing."""

import asyncio
import copy
import json
from itertools import permutations

import diskcache
import httpx
import pytest

from ain import api, config, llm as llm_mod
from ain.llm import LLM
from ain.models import Promises
from ain.orchestrator import new_job, run_pipeline

ERNIE = "baidu/ernie-5.5-flash-preview:free"
SEATS = ("bench_a", "bench_b", "bench_c")


@pytest.fixture
def live(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-or")
    monkeypatch.setattr(llm_mod, "_cache", diskcache.Cache(str(tmp_path / "llm")))

    async def no_sleep(_):
        return None

    monkeypatch.setattr(llm_mod.asyncio, "sleep", no_sleep)
    llm_mod.reset_breakers()
    yield
    llm_mod.reset_breakers()


def serve(monkeypatch, handler):
    seen: list[tuple[str, str]] = []

    def transport(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.extend((request.url.host, m) for m in (body["model"], *body.get("models", [])))
        return handler(request, body)

    real = httpx.AsyncClient
    monkeypatch.setattr(llm_mod.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(transport), **kw))
    return seen


def answer(model, content='{"ok": true}'):
    return httpx.Response(200, json={"model": model, "choices": [{"message": {"content": content}}]})


async def ask(llm, role="bench_b"):
    return await llm.json(role=role, system="Reply in JSON.", user="Statute text and proposition.", task="t", agent="Test")


def old_routing(monkeypatch):
    """Regal on ERNIE, as before 2026-12-07: what the warmed answers were cached under."""
    raw = copy.deepcopy(config._raw())
    raw["roles"]["bench_b"] = {"provider": "openrouter", "model": ERNIE, "backup": {"provider": "groq", "model": "openai/gpt-oss-20b"}}
    monkeypatch.setattr(config, "_raw", lambda: raw)


def test_the_shipped_replay_only_models():
    assert config.role("bench_b").replay_only == (("openrouter", ERNIE),)
    assert config.role("bench_a").replay_only == (("groq", "openai/gpt-oss-120b"),)


def test_a_replay_only_model_is_never_planned():
    for role in config.role_names():
        recorded = {(p, m) for p, m in config.role(role).replay_only}
        planned = {(r.prov.name, m) for r in llm_mod.plan(role, skip_cooling=False) for m in (r.model, *r.fallbacks)}
        assert not recorded & planned, role


def test_a_replay_only_model_that_is_also_a_live_route_is_refused():
    raw = copy.deepcopy(config._raw())
    raw["roles"]["bench_b"]["replay_only"] = [{"provider": "openrouter", "model": raw["roles"]["bench_b"]["model"]}]
    with pytest.raises(config.ConfigError, match="both a live route and replay_only"):
        config.validate(raw)
    raw["roles"]["bench_b"]["replay_only"] = [{"provider": "nowhere", "model": ERNIE}]
    with pytest.raises(config.ConfigError, match="unknown provider"):
        config.validate(raw)


async def test_a_live_call_never_asks_a_replay_only_model(live, monkeypatch):
    seen = serve(monkeypatch, lambda req, body: httpx.Response(429, json={"error": {"message": "free-models-per-day"}})
                 if req.url.host == "openrouter.ai" else httpx.Response(503))
    with pytest.raises(llm_mod.LLMError):
        await ask(LLM(mode="live"))  # every live route fails: still no ERNIE request
    assert seen and all(m != ERNIE for _, m in seen)


async def test_a_recorded_answer_replays_labelled_recorded_not_backup(live, monkeypatch):
    with monkeypatch.context() as m:
        old_routing(m)
        serve(m, lambda req, body: answer(body["model"], '{"from": "ernie"}'))
        await ask(LLM(mode="live"))  # warmed under the old routing
    llm_mod.reset_breakers()
    replay, info = LLM(mode="replay"), {}
    got = await replay.json(role="bench_b", system="Reply in JSON.", user="Statute text and proposition.", task="t", agent="Test", info=info)
    c = replay.calls[-1]
    assert got == {"from": "ernie"}
    assert (c.cached, c.recorded, c.fallback, c.fallback_reason, c.provider, c.model) == (True, True, False, None, "openrouter", ERNIE)
    assert info["recorded"] and not info["fallback"]


async def test_a_live_routes_answer_wins_over_a_recorded_one(live, monkeypatch):
    with monkeypatch.context() as m:
        serve(m, lambda req, body: answer(body["model"], '{"from": "flint"}'))
        await ask(LLM(mode="live"))  # today's routing
    llm_mod.reset_breakers()
    with monkeypatch.context() as m:
        old_routing(m)
        serve(m, lambda req, body: answer(body["model"], '{"from": "ernie"}'))
        await ask(LLM(mode="live"))  # and the old one: both answers are cached
    llm_mod.reset_breakers()
    replay = LLM(mode="replay")
    assert await ask(replay) == {"from": "flint"}
    assert not replay.calls[-1].recorded


class Recording(LLM):
    """Fake mode, but keeps every call's role and the exact cache-key inputs (messages, temperature, task)."""

    def __init__(self) -> None:
        super().__init__(mode="fake")
        self.prompts: list[tuple[str, list, float, str]] = []

    async def json(self, *, role, system, user, task, agent, fake=None, temperature=0.1, **kw):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        self.prompts.append((role, messages, temperature, task))
        return await super().json(role=role, system=system, user=user, task=task, agent=agent, fake=fake, temperature=temperature, **kw)


async def _sample_prompts(s: dict) -> list[tuple[str, list, float, str]]:
    name = s["file"]
    told = (Promises.model_validate_json((config.DEMO_DIR / "promises" / s["promises_file"]).read_text(encoding="utf-8"))
            if "promises_file" in s and config.ledger_enabled() else None)
    policy = ((config.DEMO_DIR / "docs" / s["policy_file"]).read_bytes(), s["policy_file"]) if "policy_file" in s else None
    llm = Recording()
    await run_pipeline(new_job(name), (config.DEMO_DIR / "docs" / name).read_bytes(), name, "sample" if s["kind"] == "text" else None,
                       "fake", confirm_timeout=1, llm=llm, policy=policy, promises=told, compare=True)
    return llm.prompts


@pytest.mark.parametrize("ledger", ["0", "1"])
def test_one_seats_recorded_answer_never_answers_another_seats_lookup(monkeypatch, ledger):
    """The cache key has no role in it, so a recorded answer could only reach another role if both sent one prompt to
    one model. Over every sample's real prompts (ledger off and on), the keys a seat's replay_only models are read
    under never meet any key another role looks up, on any route."""
    monkeypatch.setenv("AIN_LEDGER", ledger)
    prompts = [p for s in api.SAMPLES for p in asyncio.run(_sample_prompts(s))]
    lookups: dict[str, set[str]] = {}
    recorded: dict[str, set[str]] = {}
    for role, messages, temperature, task in prompts:
        live = [*llm_mod.all_routes(role), *llm_mod.plan(role, skip_cooling=False)]
        lookups.setdefault(role, set()).update(llm_mod.cache_key(r, messages, temperature, task) for r in live)
        recorded.setdefault(role, set()).update(llm_mod.cache_key(r, messages, temperature, task) for r in llm_mod.replay_routes(role))
    assert {r for r in recorded if recorded[r]} >= {"bench_a", "bench_b"}  # both seats really ran
    for seat, other in permutations(lookups, 2):
        assert not recorded.get(seat, set()) & lookups[other], f"{seat}'s recorded answer would answer {other}"
        assert not recorded.get(seat, set()) & recorded.get(other, set()), f"{seat} and {other} share a recorded answer"
