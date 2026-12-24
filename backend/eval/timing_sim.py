"""Quota-free timing harness (spec 34.1): a document through the real scheduler, on a virtual clock.

The run goes through the app's own LLM layer in `live` mode: routing (`plan()`), the RPM pacer, the per-model token
bucket, the semaphores, the 429 retries and the failover to a backup. Only the provider is played: an httpx
MockTransport answers with each agent's own offline (`fake`) answer, after a modelled latency, and holds Groq's
free-tier limits server-side. Nothing leaves the machine, no quota is spent, and the warmed disk cache is never read
or written (this run has its own in-memory cache).

Time is virtual: the event loop jumps to its next timer instead of sleeping, so a 9-minute run takes about a second
and two runs give the same numbers.

  python -m eval.timing_sim perf rmg_epz             # the perf document and a sample (default: perf + all samples)
  python -m eval.timing_sim perf --rate-limited none # no model answers 429
  python -m eval.timing_sim perf --json out.json     # the run's AnalysisResult, for scripts/run_timing.py
  python -m eval.timing_sim --pin                     # rewrite eval/timing_sim.pinned.json (tests/test_timing_sim.py)
  python -m eval.timing_sim perf rmg_epz --overlap off # pipeline.overlap_verify off for the run (spec 34.3)

The latency and output-size tables below are guesses until a live run of the perf document calibrates them
(spec 34 step 34.3). Prompts are the fake-mode prompts, the same set scripts/prompt_hashes.py hashes. Fake answers
raise fewer Adversary hypotheses than live ones, and none on a document they were not written for: such a document
can bring a `<name>.scenario.yaml` whose hypotheses stand in for the model's (see eval/docs/).
"""

from __future__ import annotations

import os

os.environ.setdefault("AIN_DENSE", "0")  # the lite backend's retrieval, and what the tests use: the pinned numbers depend on it

import argparse
import asyncio
import contextvars
import dataclasses
import json
import logging
import re
import selectors
import sys
import time
import types
from collections import Counter, deque
from pathlib import Path

import httpx
import yaml

from ain import api, config, llm as llm_mod, orchestrator
from ain.llm import LLM, estimate_tokens
from ain.models import Promises
from scripts import run_timing

DOCS = Path(__file__).parent / "docs"
PERF = DOCS / "perf_b2b_services.txt"
PINNED = Path(__file__).parent / "timing_sim.pinned.json"
PIN_DOCS = ["perf", "migrant_text"]

# Models that answer every call with an upstream 429 today (2026-12-06 photo warm: 143 such 429s on Gemma). ERNIE did
# the same until Regal moved to Flint v1.1 (`regal-flint`); it is kept so a run of the old routing still means the same.
RATE_LIMITED = ("google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free", "baidu/ernie-5.5-flash-preview:free")

# Provider limits held server-side, per model (Groq) or per account (OpenRouter): requests/min, tokens/min.
GROQ_RPM, GROQ_TPM = 30, 8000
OPENROUTER_RPM = 20

# UNCALIBRATED. Seconds per call: base + completion tokens / speed. GPT-OSS's completion includes its reasoning.
LATENCY = {
    "groq/openai/gpt-oss-120b": (0.6, 450.0),
    "groq/openai/gpt-oss-20b": (0.4, 900.0),
    "groq/qwen/qwen3.8-27b": (0.6, 400.0),
    "openrouter": (2.5, 60.0),  # any free OpenRouter model
}
REJECT_S = 0.3  # a 429 comes back fast

# UNCALIBRATED. Completion tokens per task (reasoning included).
OUTPUT = {
    "facts": 350, "risk_check": 300, "policy_check": 900,
    "adversary_hypotheses": 1600, "adversary_map": 1300, "adversary_reduce": 1300, "adversary_ground": 1500,
    "entailment": 300, "bench_opinion": 650, "bench_review": 450, "bench_review_batch": 1000, "bench_chair": 700,
    "council_chat": 500, "council_rebuttal": 500, "council_ruling": 700, "draft_memo": 2200, "ablation_plain": 900,
}
OUTPUT_DEFAULT = 500

_call: contextvars.ContextVar[tuple[str, object]] = contextvars.ContextVar("timing_sim_call")


# ------------------------------------------------------------------ the virtual clock


class VirtualLoop(asyncio.SelectorEventLoop):
    """`time()` is virtual. When nothing is ready, the selector moves the clock to the next timer instead of blocking.
    The run must do no real I/O and start no threads (`asyncio.to_thread` runs inline while the harness runs)."""

    def __init__(self) -> None:
        super().__init__(selectors.SelectSelector())
        self.now = 0.0
        real, loop = self._selector, self

        class Selector:
            def __getattr__(self, name):
                return getattr(real, name)

            def select(self, timeout=None):
                ready = real.select(0)
                if ready or timeout is None:  # no timer due: only the loop's own self-pipe could wake it
                    return ready or real.select(timeout)
                loop.now += max(0.0, timeout)
                return []

        self._selector = Selector()

    def time(self) -> float:
        return self.now


async def _inline(func, /, *args, **kwargs):
    return func(*args, **kwargs)


# ------------------------------------------------------------------ the provider


class Provider:
    """Plays Groq and OpenRouter for one run: limits, latency, usage, the remaining-tokens header, 429s."""

    def __init__(self, loop: VirtualLoop, scenario: dict | None, rate_limited: set[str]) -> None:
        self.loop = loop
        self.scenario = scenario
        self.rate_limited = rate_limited
        self.tokens: dict[str, tuple[float, float]] = {}  # groq model -> (level, at)
        self.recent: dict[str, deque[float]] = {}  # rpm window per groq model, or "openrouter"
        self.rejected = 0
        self.requests: Counter[str] = Counter()  # per model id, 429s included

    def _rpm_ok(self, key: str, rpm: int) -> bool:
        q = self.recent.setdefault(key, deque())
        while q and q[0] <= self.loop.now - 60:
            q.popleft()
        if len(q) >= rpm:
            return False
        q.append(self.loop.now)
        return True

    def _take(self, model: str, n: int) -> float:
        """Take `n` tokens from the model's per-minute budget; 0 if granted, else how long until they would be."""
        level, at = self.tokens.get(model, (float(GROQ_TPM), 0.0))
        level = min(GROQ_TPM, level + (self.loop.now - at) * GROQ_TPM / 60)
        if level < min(n, GROQ_TPM):
            self.tokens[model] = (level, self.loop.now)
            return (min(n, GROQ_TPM) - level) * 60 / GROQ_TPM
        self.tokens[model] = (level - n, self.loop.now)
        return 0.0

    def _left(self, model: str) -> int:
        return int(max(0.0, self.tokens.get(model, (float(GROQ_TPM), 0.0))[0]))

    async def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        model = body["model"]
        groq = request.url.host == "api.groq.com"
        task, fake = _call.get()
        self.requests[model] += 1
        prompt = sum(estimate_tokens(m["content"]) for m in body["messages"])
        out = OUTPUT.get(task.split(":")[0], OUTPUT_DEFAULT)
        if not groq and {model, *body.get("models", [])} <= self.rate_limited:
            self.rejected += 1
            await asyncio.sleep(REJECT_S)
            return httpx.Response(429, json={"error": {"code": 429, "message": f"{model} is temporarily rate-limited upstream"}})
        if groq:
            if not self._rpm_ok(model, GROQ_RPM):
                return httpx.Response(429, headers={"retry-after": "2"}, json={"error": {"message": "requests per minute (RPM)"}})
            short = self._take(model, prompt + out)
            if short:
                self.rejected += 1
                return httpx.Response(429, headers={"retry-after": f"{short:.2f}", "x-ratelimit-remaining-tokens": str(self._left(model))},
                                      json={"error": {"message": "tokens per minute (TPM)"}})
        elif not self._rpm_ok("openrouter", OPENROUTER_RPM):
            return httpx.Response(429, json={"error": {"message": "rate limit: free-models-per-min"}})
        base, speed = LATENCY.get(f"{'groq' if groq else 'openrouter'}/{model}", LATENCY["openrouter"])
        await asyncio.sleep(base + out / speed)
        answer = self._answer(task, fake, body)
        headers = {"x-ratelimit-remaining-tokens": str(self._left(model))} if groq else {}
        return httpx.Response(200, headers=headers, json={
            "model": model, "choices": [{"message": {"content": json.dumps(answer, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": out, "total_tokens": prompt + out},
        })

    def _answer(self, task: str, fake, body: dict) -> dict:
        if self.scenario and task == "adversary_hypotheses":
            return {"hypotheses": self.scenario["hypotheses"]}
        if self.scenario and task == "adversary_ground":
            return ground_from_prompt(body["messages"][-1]["content"])
        return fake()


_CAND = re.compile(r"^\s*<([^>]+)> .*?\[status: [^\]]*\]: (.*)$")


def ground_from_prompt(user: str) -> dict:
    """A grounding answer for a scenario's hypotheses, built from the prompt itself: each hypothesis cites its first
    candidate section, quoting a verbatim slice of the text it was shown. Every citation id comes from retrieval."""
    risks = []
    for block in re.split(r"\n\n(?=HYPOTHESIS )", user):
        head = re.match(r"HYPOTHESIS (\S+): (.*)", block)
        if not head:
            continue
        for line in block.splitlines():
            m = _CAND.match(line)
            if not m:
                continue
            piece = max(re.split(r"…|\[\.\.\.\]|\.\.\.", m.group(2)), key=len).strip()
            quote = piece[:90].rsplit(" ", 1)[0] if len(piece) > 90 else piece
            risks.append({"key": head.group(1), "keep": True, "claims": [{
                "citation_id": m.group(1), "proposition": f"{head.group(2)}: the cited section bears on this clause.", "quote": quote,
            }]})
            break
    return {"risks": risks}


# ------------------------------------------------------------------ one run


class SimLLM(LLM):
    """The live client, but it tells the provider which task (and which offline answer) each request is for."""

    async def json(self, *, task: str, fake=None, **kw):
        _call.set((task, fake))  # each concurrent call runs in its own task, so in its own copy of the context
        return await super().json(task=task, fake=fake, **kw)


def _source(name: str) -> dict:
    """A document to run: `perf`, a sample id, or a path."""
    if name == "perf":
        return {"id": "perf", "path": PERF, "kind": "text"}
    s = next((s for s in api.SAMPLES if s["id"] == name), None)
    if s:
        return {**s, "path": config.DEMO_DIR / "docs" / s["file"]}
    return {"id": Path(name).stem, "path": Path(name), "kind": "text"}


FIXES = {"a": "slot_after_wait", "b": "rpm_per_model", "c": "true_up_tokens", "d": "cooldown_s", "e": "slow_after_s"}  # spec 34.2, and 38 (e needs d)


def scheduler_for(fixes: str) -> config.Scheduler:
    """`none`, `all`, some of `abcde` ("ad": those on), or `-x` (all but x): which of spec 34.2's fixes the run uses. A
    fix that is on takes its value from config.yaml."""
    on = {"none": "", "all": "abcde"}.get(fixes) if fixes in ("none", "all") else (
        "".join(k for k in FIXES if k not in fixes[1:]) if fixes.startswith("-") else fixes)
    configured, off = config.scheduler(), config.Scheduler.off()
    return dataclasses.replace(off, **{FIXES[k]: getattr(configured, FIXES[k]) for k in on})


def simulate(name: str, rate_limited: set[str] | None = None, fixes: str | None = None, overlap: bool | None = None) -> dict:
    """Run one document; returns its AnalysisResult as a dict, with the provider's 429 count under `_sim`. `fixes`
    (see `scheduler_for`) overrides config.yaml's `scheduler:` for this run, and `overlap` its
    `pipeline.overlap_verify`; None keeps config.yaml's."""
    s = _source(name)
    path: Path = s["path"]
    scen_file = path.with_name(path.stem + ".scenario.yaml")
    scenario = yaml.safe_load(scen_file.read_text(encoding="utf-8")) if scen_file.exists() else None
    policy = ((config.DEMO_DIR / "docs" / s["policy_file"]).read_bytes(), s["policy_file"]) if "policy_file" in s else None
    told = (Promises.model_validate_json((config.DEMO_DIR / "promises" / s["promises_file"]).read_text(encoding="utf-8"))
            if "promises_file" in s and config.ledger_enabled() else None)

    loop = VirtualLoop()
    clock = types.SimpleNamespace(monotonic=loop.time, time=lambda: 1_700_000_000 + loop.time(), perf_counter=loop.time)
    provider = Provider(loop, scenario, set(RATE_LIMITED if rate_limited is None else rate_limited))
    real_client = httpx.AsyncClient
    sched = scheduler_for(fixes) if fixes is not None else None
    saved = {"scheduler": config.scheduler, "overlap": config.overlap_verify, "llm.time": llm_mod.time, "orch.time": orchestrator.time, "to_thread": asyncio.to_thread, "client": llm_mod.httpx.AsyncClient,
             "cache": llm_mod._cache, "env": {k: os.environ.get(k) for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY")}}
    try:
        llm_mod.time = orchestrator.time = clock
        if sched is not None:
            config.scheduler = lambda: sched
        if overlap is not None:
            config.overlap_verify = lambda: overlap
        asyncio.to_thread = _inline
        llm_mod.httpx.AsyncClient = lambda **kw: real_client(transport=httpx.MockTransport(provider.handle), **kw)
        llm_mod._cache = {}
        os.environ["GROQ_API_KEY"] = os.environ["OPENROUTER_API_KEY"] = "timing-sim"
        llm_mod.reset_breakers()

        async def go():
            job = orchestrator.new_job(path.name)
            job.t0 = clock.time()
            llm = SimLLM(mode="live")
            await orchestrator.run_pipeline(job, path.read_bytes(), path.name, "sample" if s["kind"] == "text" else None, "live",
                                            confirm_timeout=1, llm=llm, policy=policy, promises=told)
            return job

        job = loop.run_until_complete(go())
    finally:
        loop.close()
        llm_mod.time, orchestrator.time = saved["llm.time"], saved["orch.time"]
        config.scheduler = saved["scheduler"]
        config.overlap_verify = saved["overlap"]
        asyncio.to_thread = saved["to_thread"]
        llm_mod.httpx.AsyncClient = saved["client"]
        llm_mod._cache = saved["cache"]
        for k, v in saved["env"].items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        llm_mod.reset_breakers()
    out = job.result.model_dump(mode="json")
    out["_sim"] = {"fixes": fixes, "overlap": config.overlap_verify() if overlap is None else overlap, "rejected_429": provider.rejected, "requests": dict(sorted(provider.requests.items())),
                   "rate_limited": sorted(provider.rate_limited)}
    return out


def pin_view(result: dict) -> dict:
    """What the pinned snapshot keeps: wall time, and calls and tokens per bucket."""
    rep = run_timing.report(result)
    return {"wall_s": rep["wall_s"], "buckets": {k: {"calls": b["calls"], "tokens": b["tokens"]} for k, b in rep["buckets"].items()}}


COMPARE = ["none", "a", "b", "c", "d", "all", "-a", "-b", "-c", "-d"]


def compare(docs: list[str]) -> list[dict]:
    """Spec 34.2's fixes one at a time and all-but-one, on each document: wall time, requests to the rate-limited free
    models, and time lost failing on them."""
    rows = []
    for fixes in COMPARE:
        row = {"fixes": fixes}
        for d in docs:
            r = simulate(d, fixes=fixes)
            rep = run_timing.report(r)
            row[d] = {"wall_s": rep["wall_s"],
                      "limited_requests": sum(n for m, n in r["_sim"]["requests"].items() if m in r["_sim"]["rate_limited"]),
                      "failed_s": round(sum(b["failover_s"] for b in rep["buckets"].values()), 1)}
        rows.append(row)
    return rows


def format_compare(rows: list[dict], docs: list[str]) -> str:
    label = {"none": "none (before 34.2)", "all": "all four", **{k: f"({k}) only" for k in FIXES}, **{f"-{k}": f"all but ({k})" for k in FIXES}}
    head = "| Fixes on | " + " | ".join(f"{d} wall" for d in docs) + " | Gemma + ERNIE requests | Failed s |"
    out = [head, "|" + "---|" * (head.count("|") - 1)]
    for r in rows:
        walls = " | ".join(f"{r[d]['wall_s']:.0f} s" for d in docs)
        reqs = " / ".join(str(r[d]["limited_requests"]) for d in docs)
        failed = " / ".join(f"{r[d]['failed_s']:.0f}" for d in docs)
        out.append(f"| {label[r['fixes']]} | {walls} | {reqs} | {failed} |")
    return "\n".join(out)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # agent names carry "·"
    logging.disable(logging.WARNING)  # every 429 would log a warning
    ap = argparse.ArgumentParser()
    ap.add_argument("docs", nargs="*", help="perf, a sample id, or a path (default: perf and every sample)")
    ap.add_argument("--rate-limited", default=",".join(RATE_LIMITED), help="comma-separated model ids that answer 429, or 'none'")
    ap.add_argument("--json", help="write the (single) run's AnalysisResult here")
    ap.add_argument("--pin", action="store_true", help=f"rewrite {PINNED.name} for {', '.join(PIN_DOCS)}")
    ap.add_argument("--fixes", help="spec 34.2's scheduler fixes for this run: none, all, some of abcde, or -x (all but x)")
    ap.add_argument("--overlap", choices=["on", "off"], help="pipeline.overlap_verify for this run (default: config.yaml's)")
    ap.add_argument("--compare", action="store_true", help="each fix alone and all-but-one, as a markdown table (default docs: perf migrant_text)")
    a = ap.parse_args()
    if a.compare:
        docs = a.docs or ["perf", "migrant_text"]
        print(format_compare(compare(docs), docs))
        return
    limited = set() if a.rate_limited == "none" else {m for m in a.rate_limited.split(",") if m}
    if a.pin:
        PINNED.write_text(json.dumps({d: pin_view(simulate(d)) for d in PIN_DOCS}, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {PINNED}")
        return
    names = a.docs or ["perf", *(s["id"] for s in api.SAMPLES)]
    for name in names:
        t = time.perf_counter()
        result = simulate(name, limited, a.fixes, None if a.overlap is None else a.overlap == "on")
        if a.json:
            Path(a.json).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        print(run_timing.format_report(run_timing.report(result), f"== {name}"))
        print(f"   ({result['_sim']['rejected_429']} answers were 429s; simulated in {time.perf_counter() - t:.1f} s)\n")


if __name__ == "__main__":
    main()
