"""One live run of the perf document (spec 34.3): where its time went, next to the harness's numbers for the same routing.

The run spends real free quota (about 8 OpenRouter answers for Regal, at most one Gemma probe, and about 56K Groq
tokens), so it needs --live, and it is a night job: at most one a night (spec 34's rules). It never reads or writes the
warmed replay cache: its answers go to a throwaway cache directory, so every call is live and no sample key is touched.
Once OpenRouter's daily quota is out it stops instead of answering on a backup.

  python -m scripts.live_perf --live                 # saves runs/live_perf-<UTC time>.json, prints both tables
  python -m scripts.run_timing runs/live_perf-...json  # the saved run again
"""

from __future__ import annotations

import os

os.environ.setdefault("AIN_DENSE", "0")  # the lite backend's retrieval, as on Railway and in the harness

import argparse
import asyncio
import json
import logging
import sys
import tempfile
import time
from pathlib import Path

import diskcache

from ain import config
from ain import llm as llm_mod
from ain.orchestrator import new_job, run_pipeline
from scripts import run_timing

RESERVE = 12  # OpenRouter requests that must be left before the run starts: Regal's ~8 plus room


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="required: the run spends free quota")
    ap.add_argument("--out", help="where to save the run's AnalysisResult (default: runs/live_perf-<UTC time>.json)")
    a = ap.parse_args()
    if not a.live:
        ap.error("this run spends live free quota; pass --live (at night, at most one a night)")

    from eval import timing_sim
    from scripts.warm_clean import quota_left

    left = quota_left()
    print(f"openrouter free requests left: {left}")
    if left < RESERVE:
        sys.exit(f"stopping: fewer than {RESERVE} OpenRouter requests left")

    llm_mod._cache = diskcache.Cache(tempfile.mkdtemp(prefix="ain-live-perf-"))  # never the warmed .cache/llm
    llm_mod.halt_on_quota("openrouter")
    path = timing_sim.PERF
    t = time.time()
    result = asyncio.run(run_pipeline(new_job(path.name), path.read_bytes(), path.name, "sample", "live", confirm_timeout=1))
    out = result.model_dump(mode="json")
    dest = Path(a.out) if a.out else config.BACKEND / "runs" / f"live_perf-{time.strftime('%Y%m%dT%H%MZ', time.gmtime())}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"saved {dest} ({time.time() - t:.0f} s); openrouter left: {quota_left()}; halted: {llm_mod.halted()}\n")

    print(run_timing.format_report(run_timing.report(out), "== live perf"))
    logging.disable(logging.WARNING)
    print("\n" + run_timing.format_report(run_timing.report(timing_sim.simulate("perf")), "== harness perf (same routing)"))


if __name__ == "__main__":
    main()
