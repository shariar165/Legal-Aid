"""Spec 34.2: the scheduler stops wasting the free tier. Cache-neutral; each fix has a switch in config.yaml `scheduler:`.

(a) no concurrency slot is held while a call waits for a rate limit; (b) Groq's requests-per-minute pacer is per model;
(c) honest token accounting; (d) a free OpenRouter model that answers 429 fails fast and cools down; (e, spec 38) so does
one that is still silent after `slow_after_s`.

No network: a MockTransport plays the provider. Tests that need calls to overlap run on the timing harness's virtual
loop, where a 60 s wait takes no time but still lets the other calls run."""

import asyncio
import json
import types

import diskcache
import httpx
import pytest

from ain import api, config, llm as llm_mod
from ain.llm import LLM
from eval.timing_sim import VirtualLoop

GEMMA = config.role("bench_a").model
TPM = config.provider("groq").tpm


@pytest.fixture
def keys(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-or")
    monkeypatch.setattr(llm_mod, "_cache", diskcache.Cache(str(tmp_path / "llm")))
    llm_mod.reset_breakers()
    yield
    llm_mod.reset_breakers()


@pytest.fixture
def clock(keys, monkeypatch):
    """Waits advance a fake clock instead of sleeping (calls do not overlap)."""
    now = [1000.0]

    async def sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr(llm_mod, "time", types.SimpleNamespace(monotonic=lambda: now[0], time=lambda: 1_700_000_000 + now[0]))
    monkeypatch.setattr(llm_mod.asyncio, "sleep", sleep)
    return now


def virtual(monkeypatch, main):
    """Run `main()` on a virtual clock where concurrent calls really overlap; returns its result."""
    loop = VirtualLoop()
    monkeypatch.setattr(llm_mod, "time", types.SimpleNamespace(monotonic=loop.time, time=lambda: 1_700_000_000 + loop.time()))
    try:
        return loop.run_until_complete(main())
    finally:
        loop.close()


def serve(monkeypatch, handler):
    """`handler(request, body)` may be async; returns the request log as (host, model)."""
    seen: list[tuple[str, str]] = []

    def transport(request):
        body = json.loads(request.content)
        seen.append((request.url.host, body["model"]))
        return handler(request, body)

    real = httpx.AsyncClient
    monkeypatch.setattr(llm_mod.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(transport), **kw))
    return seen


def answer(model, total=None, remaining=None, completion=300):
    usage = {"prompt_tokens": (total or 0) - completion, "completion_tokens": completion, "total_tokens": total} if total else None
    return httpx.Response(200, headers={"x-ratelimit-remaining-tokens": remaining} if remaining else {},
                          json={"model": model, "choices": [{"message": {"content": '{"ok": true}'}}], **({"usage": usage} if usage else {})})


def upstream_429(req, body):
    return httpx.Response(429, json={"error": {"code": 429, "message": f"{body['model']} is temporarily rate-limited upstream"}})


def only(**on):
    """A scheduler with every fix off except those given."""
    import dataclasses
    return lambda: dataclasses.replace(config.Scheduler.off(), **on)


async def call(llm, role="judge", user="Statute text and proposition.", task="entailment"):
    return await llm.json(role=role, system="Reply in JSON.", user=user, task=task, agent="Test")


# ------------------------------------------------------------------ (a) no slot while waiting


@pytest.mark.parametrize("on", [True, False])
def test_a_waiting_call_leaves_the_slot_free(keys, monkeypatch, on):
    """A gpt-oss-120b call waits a minute on its token bucket; a qwen call behind it on a one-slot job goes at once."""
    monkeypatch.setattr(config, "scheduler", only(slot_after_wait=on))

    async def latency(req, body):
        await asyncio.sleep(1)
        return answer(body["model"])

    serve(monkeypatch, latency)

    async def main():
        llm = LLM(mode="live")
        llm._sem = asyncio.Semaphore(1)
        llm_mod._bucket(config.provider("groq"), config.role("reasoner").model).level = -TPM  # a minute of debt
        done = {}

        async def timed(role):
            await call(llm, role=role, user=f"{role} question")
            done[role] = asyncio.get_running_loop().time()

        await asyncio.gather(timed("reasoner"), timed("judge"))
        return done

    done = virtual(monkeypatch, main)
    if on:
        assert done["judge"] < 5 < 60 < done["reasoner"]
    else:
        assert done["judge"] > done["reasoner"] > 60  # today: the waiting call held the only slot


# ------------------------------------------------------------------ (b) per-model RPM


def test_b_the_groq_pacer_is_per_model(clock, monkeypatch):
    monkeypatch.setattr(config, "scheduler", only(rpm_per_model=("groq",)))
    serve(monkeypatch, lambda req, body: answer(body["model"]))
    groq = config.provider("groq")
    llm_mod._pacer(llm_mod.pacer_key(groq, config.role("reasoner").model)).slots = [clock[0]] * groq.rpm  # 120b's minute is full
    llm = LLM(mode="live")
    asyncio.run(call(llm, role="judge"))
    assert llm.calls[-1].wait_s == 0  # qwen has its own 30 a minute
    assert llm_mod.pacer_key(config.provider("openrouter"), GEMMA) == "openrouter"  # OpenRouter's limit is per account


def test_b_off_shares_one_pacer(clock, monkeypatch):
    monkeypatch.setattr(config, "scheduler", only())
    serve(monkeypatch, lambda req, body: answer(body["model"]))
    groq = config.provider("groq")
    llm_mod._pacer("groq").slots = [clock[0]] * groq.rpm
    llm = LLM(mode="live")
    asyncio.run(call(llm, role="judge"))
    assert llm.calls[-1].wait_s == pytest.approx(60, abs=0.01)


# ------------------------------------------------------------------ (c) honest token accounting


def bucket(role="judge"):
    return llm_mod._bucket(config.provider("groq"), config.role(role).model)


@pytest.mark.parametrize("used", [300, 3000])
def test_c_the_answer_settles_on_its_usage(clock, monkeypatch, used):
    """No remaining-tokens header: the reservation is trued up to the provider's usage, refunding or charging."""
    monkeypatch.setattr(config, "scheduler", only(true_up_tokens=True))
    serve(monkeypatch, lambda req, body: answer(body["model"], total=used))
    asyncio.run(call(LLM(mode="live")))
    assert bucket().level == pytest.approx(TPM - used) and bucket().pending == 0


def test_c_a_retry_does_not_reserve_again(clock, monkeypatch):
    monkeypatch.setattr(config, "scheduler", only(true_up_tokens=True))
    replies = iter([httpx.Response(429, headers={"retry-after": "2"}, json={"error": {"message": "tokens per minute"}})])
    serve(monkeypatch, lambda req, body: next(replies, None) or answer(body["model"], total=400))
    asyncio.run(call(LLM(mode="live")))
    assert bucket().level > TPM - 400 - 1  # one reservation, settled at 400 (plus 2 s of refill)


def test_c_a_route_that_fails_gives_its_tokens_back(clock, monkeypatch):
    monkeypatch.setattr(config, "scheduler", only(true_up_tokens=True))
    serve(monkeypatch, lambda req, body: httpx.Response(413, json={"error": {"message": "too large"}}) if req.url.host == "api.groq.com" else answer(body["model"]))
    llm = LLM(mode="live")
    asyncio.run(call(llm, role="reasoner"))
    assert llm.calls[-1].provider == "openrouter"
    assert bucket("reasoner").level == TPM and bucket("reasoner").pending == 0


def test_c_the_header_sync_counts_the_other_calls_still_pending():
    b = llm_mod._TokenBucket(8000)
    b.reserve(2000, hold=True)  # another call, still out
    b.reserve(2000, hold=True)  # this one, just answered
    b.sync("7000", mine=2000)
    assert b.level == pytest.approx(5000)  # what the provider has left, less the other call's 2000
    old = llm_mod._TokenBucket(8000)
    old.reserve(2000)
    old.reserve(2000)
    old.sync("7000")
    assert old.level == pytest.approx(4000)  # the old rule only ever lowers the level


def test_c_a_task_reserves_its_usual_output_once_seen(clock, monkeypatch):
    monkeypatch.setattr(config, "scheduler", only(true_up_tokens=True))
    serve(monkeypatch, lambda req, body: answer(body["model"], total=1500, completion=250))
    asyncio.run(call(LLM(mode="live")))
    assert llm_mod._expected_output(config.provider("groq"), config.role("judge").model, "entailment", 1000) == 250


# ------------------------------------------------------------------ (d) fail fast, cool down


def sunny_world(monkeypatch, gemma=upstream_429):
    return serve(monkeypatch, lambda req, body: gemma(req, body) if req.url.host == "openrouter.ai" else answer(body["model"]))


def test_d_a_rate_limited_free_model_is_asked_once_per_cool_down(clock, monkeypatch):
    seen = sunny_world(monkeypatch)
    llm = LLM(mode="live")
    for i in range(3):
        asyncio.run(call(llm, role="bench_a", user=f"q{i}", task="bench_opinion"))
    assert sum(h == "openrouter.ai" for h, _ in seen) == 1
    assert all(c.provider == "groq" and c.fallback and c.fallback_reason == "rate limited" for c in llm.calls)
    assert llm.calls[0].failover_s < 1  # no 1-2-4 s backoff
    clock[0] += config.scheduler().cooldown_s + 1
    asyncio.run(call(llm, role="bench_a", user="after", task="bench_opinion"))
    assert sum(h == "openrouter.ai" for h, _ in seen) == 2  # its cool-down is over: one probe


def test_d_concurrent_calls_send_one_probe(keys, monkeypatch):
    """Sunny's opinions start together; only one request reaches the 429ing model, not one per parallel slot."""
    async def gemma(req, body):
        await asyncio.sleep(2)
        return upstream_429(req, body)

    seen = sunny_world(monkeypatch, gemma)

    async def main():
        llm = LLM(mode="live")
        await asyncio.gather(*(call(llm, role="bench_a", user=f"q{i}", task="bench_opinion") for i in range(6)))
        return llm

    llm = virtual(monkeypatch, main)
    assert sum(h == "openrouter.ai" for h, _ in seen) == 1
    assert len(llm.calls) == 6 and all(c.fallback_reason == "rate limited" for c in llm.calls)


def test_d_the_account_per_minute_limit_does_not_cool_the_model(clock, monkeypatch):
    per_min = lambda req, body: httpx.Response(429, json={"error": {"message": "Rate limit exceeded: free-models-per-min."}})  # noqa: E731
    seen = sunny_world(monkeypatch, per_min)
    asyncio.run(call(LLM(mode="live"), role="bench_a", task="bench_opinion"))
    assert sum(h == "openrouter.ai" for h, _ in seen) == 3  # today's three tries
    assert not llm_mod.is_cooling("openrouter", GEMMA)


def test_d_the_last_route_is_never_cooled(clock, monkeypatch):
    """`fast` falls back to Gemma; with Groq refusing the key, Gemma is the last route: today's 6 tries, no cool-down."""
    def handler(req, body):
        if req.url.host == "api.groq.com":
            return httpx.Response(401, json={"error": {"message": "invalid key"}})
        return upstream_429(req, body)

    seen = serve(monkeypatch, handler)
    with pytest.raises(llm_mod.LLMError):
        asyncio.run(call(LLM(mode="live"), role="fast", task="facts"))
    assert sum(h == "openrouter.ai" for h, _ in seen) == 6
    assert not llm_mod.is_cooling("openrouter", config.role("fast").backup.model)


def test_d_a_role_keeps_a_cooling_model_when_it_has_nothing_else(keys, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    for m in (GEMMA, *config.role("bench_a").fallbacks):  # a 429 cools every model of the route
        llm_mod.mark_cooling("openrouter", m, 600)
    routes = LLM(mode="live").routes("bench_a")
    assert routes and routes[0].model == GEMMA


def test_d_a_cached_answer_from_a_cooling_model_is_still_used(clock, monkeypatch):
    serve(monkeypatch, lambda req, body: answer(body["model"]))
    llm = LLM(mode="live")
    asyncio.run(call(llm, role="bench_a", task="bench_opinion"))
    llm_mod.mark_cooling("openrouter", GEMMA, 600)
    asyncio.run(call(llm, role="bench_a", task="bench_opinion"))
    assert llm.calls[-1].cached and llm.calls[-1].model == GEMMA


def test_d_health_lists_cooling_models(keys):
    llm_mod.mark_cooling("openrouter", GEMMA, 600)
    cooling = api.health()["cooling"]
    assert [(c["provider"], c["model"]) for c in cooling] == [("openrouter", GEMMA)]
    assert 590 <= cooling[0]["seconds_left"] <= 600


def test_d_off_keeps_the_backoff(clock, monkeypatch):
    monkeypatch.setattr(config, "scheduler", only())
    seen = sunny_world(monkeypatch)
    llm = LLM(mode="live")
    asyncio.run(call(llm, role="bench_a", task="bench_opinion"))
    asyncio.run(call(llm, role="bench_a", user="again", task="bench_opinion"))
    assert sum(h == "openrouter.ai" for h, _ in seen) == 6


# ------------------------------------------------------------------ (e) a free model that is too slow


FLINT = config.role("bench_b").model


def slow_world(monkeypatch, seconds):
    async def handler(req, body):
        await asyncio.sleep(seconds if req.url.host == "openrouter.ai" else 1)
        return answer(body["model"])

    return serve(monkeypatch, handler)


def regal(monkeypatch, n=3):
    async def main():
        llm, loop = LLM(mode="live"), asyncio.get_running_loop()
        await asyncio.gather(*(call(llm, role="bench_b", user=f"q{i}", task="bench_opinion") for i in range(n)))
        await call(llm, role="bench_b", user="later", task="bench_opinion")
        return llm, loop.time()

    return virtual(monkeypatch, main)


def test_e_a_slow_free_model_is_left_for_the_backup_and_says_so(keys, monkeypatch):
    """On the live site Flint took 3 to 6 minutes for one answer, and the queue behind it up to 17."""
    monkeypatch.setattr(config, "scheduler", only(cooldown_s=600, slow_after_s=90))
    seen = slow_world(monkeypatch, 400)
    llm, took = regal(monkeypatch)
    assert sum(h == "openrouter.ai" for h, _ in seen) == 1 and took < 120
    assert len(llm.calls) == 4 and all(c.provider == "groq" and c.fallback and c.fallback_reason == "too slow" for c in llm.calls)
    assert {c["why"] for c in api.health()["cooling"]} <= {"too slow"}


@pytest.mark.parametrize(("limit", "seconds"), [(90, 60), (0, 400)])
def test_e_leaves_an_answer_in_time_alone_and_can_be_switched_off(keys, monkeypatch, limit, seconds):
    monkeypatch.setattr(config, "scheduler", only(cooldown_s=600, slow_after_s=limit))
    slow_world(monkeypatch, seconds)
    llm, _ = regal(monkeypatch)
    assert all(c.model == FLINT and not c.fallback for c in llm.calls)


def test_e_the_last_route_may_take_its_time(keys, monkeypatch):
    monkeypatch.setattr(config, "scheduler", only(cooldown_s=600, slow_after_s=90))
    monkeypatch.delenv("GROQ_API_KEY")
    slow_world(monkeypatch, 400)
    llm, _ = regal(monkeypatch, n=1)
    assert all(c.model == FLINT for c in llm.calls)
