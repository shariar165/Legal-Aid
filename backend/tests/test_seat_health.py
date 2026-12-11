"""Seat health: a withdrawn judge model is found by one ping and the seat moves to a model of another family.

No network: the providers are played by a MockTransport (tests/test_llm_routing.py)."""

import logging
import time

import httpx
import pytest

from ain import config, seat_health
from ain import llm as llm_mod
from ain.llm import LLM
from tests.test_llm_routing import answer, call, live, serve  # noqa: F401 - `live` is a fixture

GONE = "no longer available on OpenRouter: no provider serves this model anymore"
GREY_BACKUP = config.role("bench_c").backup.model
QWEN = config.role("bench_c").model


def gone(*models):
    """Providers that 404 for these models, as OpenRouter did for Xing 4.0, and answer for every other."""

    def handler(req, body):
        if body["model"] in models:
            return httpx.Response(404, json={"error": {"message": f"{body['model']} is {GONE}", "code": 404}})
        return answer(body["model"])

    return handler


@pytest.fixture
def checking(live, monkeypatch):  # noqa: F811
    monkeypatch.setenv("AIN_LLM_MODE", "live")
    monkeypatch.setattr(seat_health, "_last", [])


def pings(seen):
    return [b["model"] for _, b in seen if b["messages"] == seat_health.PING]


async def test_one_ping_per_seat_when_every_model_is_served(checking, monkeypatch):
    seen = serve(monkeypatch, gone())
    report = await seat_health.check_seats()
    assert sorted(pings(seen)) == sorted(config.role(r).model for r in seat_health.SEATS)
    assert [h.using for h in report] == [h.configured for h in report] and not any(h.warning for h in report)
    assert llm_mod.plan("bench_c") == llm_mod.all_routes("bench_c"), "nothing moves while every model answers"


async def test_a_withdrawn_model_moves_the_seat_to_its_backup_and_names_the_shared_family(checking, monkeypatch, caplog):
    # Grey's backup is Regal's model (Flint is the one free family left besides Gemma), so the move is labelled
    seen = serve(monkeypatch, gone(QWEN))
    with caplog.at_level(logging.WARNING, logger="ain.seat_health"):
        report = await seat_health.check_seats()
    grey = next(h for h in report if h.role == "bench_c")
    assert grey.gone == [f"groq/{QWEN}"] and grey.using == f"openrouter/{GREY_BACKUP}" and grey.same_family_as == ["Regal"]
    assert config.model_family(GREY_BACKUP) == config.model_family(config.role("bench_b").model)
    assert config.model_family(GREY_BACKUP) not in {config.model_family(config.role(r).model) for r in ("chairman", "bench_a")}
    assert f"Grey's model groq/{QWEN} is gone; Grey now answers on openrouter/{GREY_BACKUP}, the same family as Regal." in caplog.text
    assert seat_health.last() == report

    # Grey's calls now go straight to the replacement, marked as a fallback, with no request spent on the 404
    before = len(seen)
    llm = LLM(mode="live")
    await call(llm, role="bench_c", user="A claim for Grey.")
    assert [b["model"] for _, b in seen[before:]] == [GREY_BACKUP]
    assert llm.calls[-1].model == GREY_BACKUP and llm.calls[-1].fallback


async def test_with_no_other_family_left_the_seat_takes_one_and_says_which_it_shares(checking, monkeypatch, caplog):
    sunny = [m for r in llm_mod.all_routes("bench_a") if not r.backup for m in (r.model, *r.fallbacks)]
    serve(monkeypatch, gone(*sunny, config.role("bench_b").model))
    with caplog.at_level(logging.WARNING, logger="ain.seat_health"):
        report = {h.name: h for h in await seat_health.check_seats()}
    # Groq serves only two judge families: once OpenRouter's judges are gone, Sunny and Regal both land on GPT-OSS
    assert report["Sunny"].using == f"groq/{config.role('bench_a').backup.model}"
    assert report["Regal"].using == f"groq/{config.role('bench_b').backup.model}"
    assert report["Regal"].same_family_as == ["Sunny", "Chief Justice"]
    assert "the same family as Sunny and Chief Justice" in caplog.text
    assert report["Grey"].using == report["Grey"].configured


async def test_a_rate_limit_is_not_gone(checking, monkeypatch):
    def handler(req, body):
        if body["model"] == QWEN:
            return httpx.Response(429, json={"error": {"message": "Rate limit reached for model on tokens per minute"}}, headers={"retry-after": "120"})
        return answer(body["model"])

    serve(monkeypatch, handler)
    grey = next(h for h in await seat_health.check_seats() if h.role == "bench_c")
    assert grey.using == grey.configured and not grey.gone


async def test_pings_are_kept_for_six_hours(checking, monkeypatch):
    seen = serve(monkeypatch, gone(QWEN))
    await seat_health.check_seats()
    sent = len(pings(seen))
    llm_mod.reset_breakers()  # a restart: the routing state is gone, the cached pings are not
    report = await seat_health.check_seats()
    assert len(pings(seen)) == sent, "a restart within six hours spends no request"
    assert next(h for h in report if h.role == "bench_c").using == f"openrouter/{GREY_BACKUP}"
    assert llm_mod.is_gone("groq", QWEN)

    real = time.time
    monkeypatch.setattr(seat_health.time, "time", lambda: real() + seat_health.TTL_S + 1)
    await seat_health.check_seats()
    assert len(pings(seen)) > sent, "older than six hours: ping again"


async def test_a_404_on_an_ordinary_call_skips_that_model_from_then_on(live, monkeypatch):  # noqa: F811
    seen = serve(monkeypatch, gone(QWEN))
    llm = LLM(mode="live")
    await call(llm, role="bench_c", user="first")
    assert [b["model"] for _, b in seen] == [QWEN, GREY_BACKUP]
    await call(llm, role="bench_c", user="second")
    assert [b["model"] for _, b in seen[2:]] == [GREY_BACKUP]
    assert llm.calls[-1].fallback


async def test_no_ping_outside_live_mode(checking, monkeypatch):
    monkeypatch.setenv("AIN_LLM_MODE", "replay")
    seen = serve(monkeypatch, gone())
    assert await seat_health.check_seats() == [] and seen == []


async def test_the_next_model_in_the_chain_is_skipped_when_it_shares_a_family(checking, monkeypatch):
    # the Chief Justice on a Gemma model: Sunny's own Gemma fallback would then share its family, so Sunny skips it
    monkeypatch.setitem(config._raw()["roles"]["chairman"], "model", "google/gemma-4-26b-a4b-it:free")
    primary, fallback = config.role("bench_a").model, config.role("bench_a").fallbacks[0]
    seen = serve(monkeypatch, gone(primary))
    sunny = next(h for h in await seat_health.check_seats() if h.role == "bench_a")
    backup = config.role("bench_a").backup.model
    assert sunny.using == f"groq/{backup}" and sunny.same_family_as == []
    assert [r.model for r in llm_mod.plan("bench_a")] == [backup, fallback], "the pick first, the rest still there"
    before = len(seen)
    await call(LLM(mode="live"), role="bench_a", user="A claim for Sunny.")
    assert [b["model"] for _, b in seen[before:]] == [backup]


async def test_an_answer_from_a_promoted_fallback_is_still_marked_as_one(checking, monkeypatch):
    primary, fallback = config.role("bench_a").model, config.role("bench_a").fallbacks[0]
    seen = serve(monkeypatch, gone(primary))
    sunny = next(h for h in await seat_health.check_seats() if h.role == "bench_a")
    assert sunny.using == f"openrouter/{fallback}"
    llm = LLM(mode="live")
    before = len(seen)
    await call(llm, role="bench_a", user="A claim for Sunny.")
    assert [b["model"] for _, b in seen[before:]] == [fallback] and "models" not in seen[-1][1]
    assert llm.calls[-1].model == fallback and llm.calls[-1].fallback, "not Sunny's configured model, so the trace says so"


# ------------------------------------------------------------------ a rejected key (401 / 403)

SECRET = "sk-or-v1-echoed-back"  # a provider reply may echo request details: none of it may reach a log or a report
SUNNY_BACKUP = config.role("bench_a").backup.model
REGAL_BACKUP = config.role("bench_b").backup.model


def refused(status=401):
    """OpenRouter refuses our key for every model, as it did with the revoked key in November 2026; Groq answers."""

    def handler(req, body):
        if req.url.host == "openrouter.ai":
            return httpx.Response(status, json={"error": {"message": f"User not found for key {SECRET}", "code": status}})
        return answer(body["model"])

    return handler


@pytest.mark.parametrize("status", [401, 403])
async def test_a_rejected_key_marks_the_seat_key_rejected_and_moves_it(checking, monkeypatch, caplog, status):
    seen = serve(monkeypatch, refused(status))
    with caplog.at_level(logging.DEBUG):
        report = {h.name: h for h in await seat_health.check_seats()}
    sunny, regal, grey = report["Sunny"], report["Regal"], report["Grey"]
    assert sunny.status == "key_rejected" and sunny.key_rejected == ["openrouter"] and sunny.gone == []
    assert sunny.using == f"groq/{SUNNY_BACKUP}" and regal.using == f"groq/{REGAL_BACKUP}"
    assert sunny.warning.startswith(f"Sunny's openrouter key was rejected; Sunny now answers on groq/{SUNNY_BACKUP}")
    assert grey.status == "ok" and grey.using == grey.configured and not grey.warning
    assert not any(llm_mod.is_gone("openrouter", m) for _, b in seen for m in [b["model"]]), "the key, not the model"
    or_pings = [b["model"] for host, b in seen if host == "openrouter.ai" and b["messages"] == seat_health.PING]
    # one refusal speaks for the provider: no OpenRouter fallback model is pinged, only the seats' own models
    assert or_pings and set(or_pings) <= {config.role("bench_a").model, config.role("bench_b").model}

    from ain import api

    seats = {s["name"]: s for s in api.health()["seats"]}
    assert seats["Sunny"]["status"] == "key_rejected" and seats["Grey"]["status"] == "ok"
    assert SECRET not in caplog.text and SECRET not in repr(api.health()) and "test-or" not in caplog.text

    # Sunny's calls go straight to Groq, and the answer says why it is a fallback
    before = len(seen)
    llm = LLM(mode="live")
    await call(llm, role="bench_a", user="A claim for Sunny.")
    assert [b["model"] for _, b in seen[before:]] == [SUNNY_BACKUP]
    assert llm.calls[-1].fallback and llm.calls[-1].fallback_reason == "key rejected"


async def test_a_rejected_key_on_an_ordinary_call_falls_back_and_says_why(live, monkeypatch, caplog):  # noqa: F811
    seen = serve(monkeypatch, refused())
    llm = LLM(mode="live")
    info: dict = {}
    with caplog.at_level(logging.DEBUG):
        await llm.json(role="bench_a", system="Reply in JSON.", user="A claim.", task="t", agent="Test", info=info)
    assert [h for h, _ in seen] == ["openrouter.ai", "api.groq.com"]
    assert info["fallback"] and info["fallback_reason"] == "key rejected" and info["model"] == SUNNY_BACKUP
    assert "openrouter key rejected (401)" in caplog.text and SECRET not in caplog.text
    assert not llm_mod.is_gone("openrouter", config.role("bench_a").model)


async def test_every_route_refused_fails_without_quoting_the_reply(live, monkeypatch):  # noqa: F811
    serve(monkeypatch, lambda req, body: httpx.Response(401, json={"error": {"message": f"bad key {SECRET}"}}))
    with pytest.raises(llm_mod.LLMError) as e:
        await call(LLM(mode="live"), role="bench_a")
    assert "key rejected (401)" in str(e.value) and SECRET not in str(e.value)


async def test_a_replaced_key_is_seen_at_the_next_start(checking, monkeypatch):
    now = {"handler": refused()}
    seen = serve(monkeypatch, lambda req, body: now["handler"](req, body))
    await seat_health.check_seats()
    llm_mod.reset_breakers()  # a restart with the new key, within six hours of the last check
    now["handler"] = gone()
    seen.clear()
    sunny = next(h for h in await seat_health.check_seats() if h.name == "Sunny")
    assert sunny.status == "ok" and sunny.using == sunny.configured and not sunny.key_rejected
    assert config.role("bench_a").model in pings(seen), "a rejected ping is not kept: the new key gets pinged"
    assert llm_mod.plan("bench_a") == llm_mod.all_routes("bench_a")


def test_a_judge_opinion_carries_the_fallback_reason():
    from ain.agents import bench

    p = bench.BY_ID["happy"]
    op = {"verdict": "supports", "severity": "high", "reasoning": "r"}
    fell = bench._clean(p, SUNNY_BACKUP, op, {"fallback": True, "fallback_reason": "key rejected"})
    assert fell.fallback and fell.fallback_reason == "key rejected"
    assert bench._clean(p, "m", op, {"fallback": False, "fallback_reason": "key rejected"}).fallback_reason is None
