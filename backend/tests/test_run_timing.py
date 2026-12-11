"""scripts/run_timing.py (spec 34.1): per-bucket sums and the bucket each stage waited on, from a result's trace."""

from scripts import run_timing


def ev(t, agent, provider, model, role="reasoner", task="adversary_ground", **d):
    return {"t": t, "type": "llm_call", "agent": agent, "message": f"{provider}/{model}",
            "data": {"role": role, "task": task, "provider": provider, "model": model, "chars": 3000, **d}}


RESULT = {"trace": [
    {"t": 0.0, "type": "start", "data": {}},
    ev(10.0, "Adversarial Counsel", "groq", "openai/gpt-oss-120b", wait_s=0.0, http_s=4.0, prompt_tokens=3900, completion_tokens=1100),
    ev(40.0, "Adversarial Counsel", "groq", "openai/gpt-oss-120b", wait_s=30.0, http_s=4.0, prompt_tokens=3800, completion_tokens=1200),
    ev(41.0, "Citation Verifier", "groq", "qwen/qwen3.8-27b", role="judge", task="entailment", wait_s=0.5, http_s=0.5),  # no usage
    # Sunny: three 429s on Gemma (7 s), then the Groq backup answered
    ev(50.0, "Virtual Bench · Remedies (Sunny, Justice A)", "groq", "openai/gpt-oss-120b", role="bench_a", task="bench_opinion",
       fallback=True, wait_s=1.0, http_s=2.0, failover_s=7.0, prompt_tokens=2000, completion_tokens=600),
    ev(51.0, "Memo Drafter", "groq", "openai/gpt-oss-120b", cached=True),
    {"t": 52.5, "type": "done", "data": {}},
]}


def test_buckets_sum_real_usage_and_estimate_the_rest():
    rep = run_timing.report(RESULT)
    big = rep["buckets"]["groq/openai/gpt-oss-120b"]
    assert (big["calls"], big["cached"], big["tokens"], big["estimated"]) == (3, 1, 3900 + 1100 + 3800 + 1200 + 2600, False)
    assert (big["wait_s"], big["busy_s"]) == (31.0, 10.0)
    qwen = rep["buckets"]["groq/qwen/qwen3.8-27b"]
    assert qwen["estimated"] and qwen["tokens"] == 3000 // 3 + run_timing.OUTPUT_GUESS
    assert rep["wall_s"] == 52.5


def test_failover_counts_against_the_route_that_failed():
    rep = run_timing.report(RESULT)
    gemma = rep["buckets"]["openrouter/google/gemma-4-31b-it:free"]  # bench_a's configured primary
    assert (gemma["calls"], gemma["failover_s"], gemma["failovers"]) == (0, 7.0, 1)
    assert rep["buckets"]["groq/openai/gpt-oss-120b"]["failover_s"] == 0


def test_each_stage_names_the_bucket_it_waited_on():
    stages = {s["agent"]: s for s in run_timing.report(RESULT)["stages"]}
    adv = stages["Adversarial Counsel"]
    assert (adv["start"], adv["end"], adv["waited_on"], adv["waited_s"]) == (6.0, 40.0, "groq/openai/gpt-oss-120b", 30.0)
    assert stages["Virtual Bench · Remedies (Sunny, Justice A)"]["waited_on"] == "openrouter/google/gemma-4-31b-it:free"
    assert stages["Memo Drafter"]["waited_on"] is None


def test_a_result_saved_before_spec_34_still_reads():
    old = {"trace": [{"t": 3.0, "type": "llm_call", "agent": "Risk Analyst", "message": "groq/openai/gpt-oss-120b",
                      "data": {"role": "reasoner", "chars": 900, "cached": False}}]}
    b = run_timing.report(old)["buckets"]["groq/openai/gpt-oss-120b"]
    assert b["calls"] == 1 and b["estimated"] and b["tokens"] == 300 + run_timing.OUTPUT_GUESS
    assert "~1,300" in run_timing.format_report(run_timing.report(old))
