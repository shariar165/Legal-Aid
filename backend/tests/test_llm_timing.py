"""Per-call timing and usage (spec 34.1): where each live call's time went, and what the provider said it cost.

No network: a MockTransport plays the provider (tests/test_llm_routing.py), and a fake clock stands in for the waits,
so a 60 s pacing wait takes no time and still shows up as 60 s."""

import json
import types

import diskcache
import httpx
import pytest

from ain import api, config, llm as llm_mod
from ain.llm import LLM
from ain.orchestrator import new_job, run_pipeline


@pytest.fixture
def clock(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-or")
    monkeypatch.setattr(llm_mod, "_cache", diskcache.Cache(str(tmp_path / "llm")))
    now = [1000.0]

    async def sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr(llm_mod, "time", types.SimpleNamespace(monotonic=lambda: now[0], time=lambda: 1_700_000_000 + now[0]))
    monkeypatch.setattr(llm_mod.asyncio, "sleep", sleep)
    llm_mod.reset_breakers()
    yield now
    llm_mod.reset_breakers()


def serve(monkeypatch, handler):
    real = httpx.AsyncClient
    monkeypatch.setattr(llm_mod.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(lambda r: handler(r, json.loads(r.content))), **kw))


def answer(model, usage=(1200, 300), remaining="5400"):
    return httpx.Response(200, headers={"x-ratelimit-remaining-tokens": remaining},
                          json={"model": model, "choices": [{"message": {"content": '{"ok": true}'}}],
                                "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1], "total_tokens": sum(usage)}})


async def call(llm, role="judge", user="Statute text and proposition."):
    return await llm.json(role=role, system="Reply in JSON.", user=user, task="entailment", agent="Test")


async def test_usage_and_remaining_tokens_land_on_the_call(clock, monkeypatch):
    serve(monkeypatch, lambda req, body: answer(body["model"]))
    llm = LLM(mode="live")
    await call(llm)
    c = llm.calls[-1]
    assert (c.task, c.provider, c.prompt_tokens, c.completion_tokens, c.remaining_tokens) == ("entailment", "groq", 1200, 300, 5400)
    assert c.wait_s == 0 and c.failover_s == 0 and not c.cached


async def test_a_pacing_wait_shows_as_wait(clock, monkeypatch):
    serve(monkeypatch, lambda req, body: answer(body["model"]))
    prov = config.provider("groq")
    llm_mod._pacer(llm_mod.pacer_key(prov, config.role("judge").model)).slots = [clock[0]] * prov.rpm  # a full minute's requests just went out
    llm = LLM(mode="live")
    await call(llm)
    assert llm.calls[-1].wait_s == pytest.approx(60, abs=0.01)


async def test_time_on_a_route_that_failed_is_failover(clock, monkeypatch):
    """Without spec 34.2d's fail-fast, Sunny's Gemma answers 429 three times (1, 2 and 4 s apart), then the Groq backup
    answers: those 7 s are failover."""
    monkeypatch.setattr(config, "scheduler", lambda: config.Scheduler(cooldown_s=0))
    def handler(req, body):
        if req.url.host == "openrouter.ai":
            return httpx.Response(429, json={"error": {"message": "rate-limited upstream"}})
        return answer(body["model"])

    serve(monkeypatch, handler)
    llm = LLM(mode="live")
    await call(llm, role="bench_a")
    c = llm.calls[-1]
    assert c.fallback and c.provider == "groq"
    assert c.failover_s == pytest.approx(1 + 2 + 4, abs=0.01)
    assert c.wait_s == 0  # the backup itself went straight out


async def test_a_cached_answer_carries_zeros(clock, monkeypatch):
    serve(monkeypatch, lambda req, body: answer(body["model"]))
    llm = LLM(mode="live")
    await call(llm)
    await call(llm)
    c = llm.calls[-1]
    assert c.cached and (c.wait_s, c.http_s, c.failover_s, c.prompt_tokens, c.completion_tokens, c.remaining_tokens) == (0, 0, 0, 0, 0, None)


async def test_llm_call_events_carry_the_timing_fields():
    s = next(s for s in api.SAMPLES if s["id"] == "migrant_text")
    job = new_job(s["file"])
    await run_pipeline(job, (config.DEMO_DIR / "docs" / s["file"]).read_bytes(), s["file"], "sample", "fake", confirm_timeout=1)
    ev = next(e for e in job.events if e.type == "llm_call")
    for key in ("task", "provider", "model", "wait_s", "http_s", "failover_s", "prompt_tokens", "completion_tokens", "remaining_tokens"):
        assert key in ev.data, key
    assert ev.data["wait_s"] == 0  # fake answers cost nothing

