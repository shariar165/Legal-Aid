"""eval/timing_sim.py (spec 34.1): the real scheduler on a virtual clock, pinned so a change that adds tokens or time
shows up here. After an intended change: python -m eval.timing_sim --pin, and say why in the PR."""

import json

import pytest

from ain import config
from eval import timing_sim
from scripts import run_timing


@pytest.fixture(scope="module")
def perf():
    return timing_sim.simulate("perf")


def test_pinned_runs_hold(perf):
    pinned = json.loads(timing_sim.PINNED.read_text(encoding="utf-8"))
    assert set(pinned) == set(timing_sim.PIN_DOCS)
    assert timing_sim.pin_view(perf) == pinned["perf"]
    for name in timing_sim.PIN_DOCS[1:]:
        assert timing_sim.pin_view(timing_sim.simulate(name)) == pinned[name], name


def test_a_run_is_deterministic(perf):
    assert run_timing.report(timing_sim.simulate("perf")) == run_timing.report(perf)


def test_adversary_grounding_queues_on_gpt_oss_120b(perf):
    """Screenshot 2 (live, 2026-12-03): the grounding calls waited 15.9, 47.1, 73.4 and 102.6 s on gpt-oss-120b's
    8K tokens per minute, about 30 s apart, since each one is about 4K tokens."""
    grounding = sorted((c for c in run_timing.calls(perf) if c["task"] == "adversary_ground"), key=lambda c: c["wait"])
    assert len(grounding) >= 4
    assert {c["bucket"] for c in grounding} == {"groq/openai/gpt-oss-120b"}
    gaps = [b["wait"] - a["wait"] for a, b in zip(grounding[1:], grounding[2:])]
    assert gaps and all(20 <= g <= 45 for g in gaps), gaps
    assert all(c["tokens"] > 3000 for c in grounding)


@pytest.fixture(scope="module")
def perf_before():
    return timing_sim.simulate("perf", fixes="none")


def test_before_34_2_sunny_spent_three_requests_on_gemma_per_opinion(perf_before):
    """Gemma answers 429 to every call today: without spec 34.2 each of Sunny's calls asked it 3 times, then fell back to
    its Groq backup (gpt-oss-20b since spec 34.3)."""
    sunny = [c for c in run_timing.calls(perf_before) if c["role"] == "bench_a" and not c["cached"]]
    assert sunny and all(c["fallback"] and c["bucket"] == f"groq/{config.role('bench_a').backup.model}" for c in sunny)
    assert perf_before["_sim"]["requests"][config.role("bench_a").model] == 3 * len(sunny)


def test_with_34_2_gemma_gets_one_request_per_cool_down_and_the_run_is_faster(perf, perf_before):
    """The perf run fits in one cool-down window: one request to Gemma, and Sunny's backup answers the rest. Regal's
    Flint answers, so Regal never falls back."""
    assert perf["_sim"]["requests"][config.role("bench_a").model] == 1
    regal = [c for c in run_timing.calls(perf) if c["role"] == "bench_b" and not c["cached"]]
    assert regal and not any(c["fallback"] for c in regal)
    assert perf["_sim"]["requests"][config.role("bench_b").model] == len(regal)
    assert run_timing.report(perf)["wall_s"] < run_timing.report(perf_before)["wall_s"]


def test_sunny_leaves_the_adversarys_bucket(perf):
    """Spec 34.3: Sunny's backup answers on gpt-oss-20b, so gpt-oss-120b keeps its 8K tokens a minute for the Adversary,
    the Chief Justice and the memo."""
    sunny = {c["bucket"] for c in run_timing.calls(perf) if c["role"] == "bench_a" and not c["cached"]}
    assert sunny == {f"groq/{config.role('bench_a').backup.model}"}
    assert f"groq/{config.role('reasoner').model}" not in sunny


def test_overlap_verify_is_on_and_saves_time_on_a_labour_contract():
    """Spec 34.3: pipeline.overlap_verify is on because the harness shows the drop; on rmg_epz the playbook's claims are
    checked while the Adversary works."""
    assert config.overlap_verify()
    on, off = (run_timing.report(timing_sim.simulate("rmg_epz", overlap=o))["wall_s"] for o in (True, False))
    assert on < off


def test_nothing_rate_limited_means_no_failover():
    result = timing_sim.simulate("perf", rate_limited=set())
    assert not any(c["fallback"] for c in run_timing.calls(result))
    assert result["_sim"]["requests"][config.role("bench_a").model] > 0  # Sunny answered on Gemma itself


def test_the_perf_document_is_not_a_sample():
    from ain import api
    assert timing_sim.PERF.name not in {s["file"] for s in api.SAMPLES}
    assert not (config.DEMO_DIR / "docs" / timing_sim.PERF.name).exists()


def test_the_live_perf_run_needs_live_and_never_starts_without_it(monkeypatch):
    """scripts/live_perf.py spends free quota, so it refuses to start (and asks no API) without --live."""
    import sys
    from scripts import live_perf, warm_clean
    monkeypatch.setattr(warm_clean, "quota_left", lambda: pytest.fail("asked OpenRouter without --live"))
    monkeypatch.setattr(sys, "argv", ["live_perf"])
    with pytest.raises(SystemExit):
        live_perf.main()
