"""Where a run's time went (spec 34.1): per rate-limit bucket and per stage, from one saved result.

Reads an AnalysisResult JSON (a live run's file, or eval/timing_sim.py's output) and uses the `llm_call` trace events,
which carry each call's wait, HTTP time, failover time and the provider's token usage. A result saved before spec 34.1
has none of these: its token column then falls back to an estimate from the prompt's length, marked `~`.

  python -m scripts.run_timing path/to/result.json [--json]

A bucket is one provider/model: Groq's free limits (30 RPM, 8K TPM, 1K RPD, 200K TPD) are per model. A stage is one
agent; the bucket it "waited on" is the one where its calls spent the most time waiting or failing over.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

OUTPUT_GUESS = 1000  # output tokens assumed per call when the provider sent no usage (llm._post reserves the same)


def _bucket(ev: dict) -> str:
    d = ev.get("data") or {}
    if d.get("provider") and d.get("model"):
        return f"{d['provider']}/{d['model']}"
    return (ev.get("message") or "?").removesuffix(" (cached)")  # results saved before spec 34.1


def _primary(role: str) -> str | None:
    """The role's configured primary model as a bucket name: where a fallback call's failover time was spent."""
    from ain import llm  # late: reading a result file should not need the app unless a call failed over

    try:
        r = llm.all_routes(role)[0]
    except Exception:  # a role this config no longer has
        return None
    return f"{r.prov.name}/{r.model}"


def calls(result: dict) -> list[dict]:
    """One row per model call, with its start and end on the run's clock (seconds since the job started)."""
    out = []
    for ev in result.get("trace") or []:
        if ev.get("type") != "llm_call":
            continue
        d = ev.get("data") or {}
        wait, http, failover = (float(d.get(k) or 0) for k in ("wait_s", "http_s", "failover_s"))
        real = int(d.get("prompt_tokens") or 0) + int(d.get("completion_tokens") or 0)
        cached = bool(d.get("cached"))
        out.append({
            "agent": ev.get("agent") or "?", "task": d.get("task") or "", "role": d.get("role") or "", "bucket": _bucket(ev),
            "cached": cached, "fallback": bool(d.get("fallback")), "end": float(ev.get("t") or 0),
            "start": float(ev.get("t") or 0) - wait - http - failover, "wait": wait, "http": http, "failover": failover,
            "tokens": 0 if cached else real or int(d.get("chars") or 0) // 3 + OUTPUT_GUESS, "estimated": not cached and not real,
            "remaining": d.get("remaining_tokens"),
            "failed_on": (_primary(d.get("role") or "") if failover else None) or _bucket(ev),
        })
    return out


def report(result: dict) -> dict:
    rows = calls(result)
    buckets: dict[str, dict] = defaultdict(lambda: {"calls": 0, "cached": 0, "tokens": 0, "estimated": False, "wait_s": 0.0,
                                                    "busy_s": 0.0, "failover_s": 0.0, "failovers": 0})
    for c in rows:
        b = buckets[c["bucket"]]
        if c["cached"]:
            b["cached"] += 1
            continue
        b["calls"] += 1
        b["tokens"] += c["tokens"]
        b["estimated"] |= c["estimated"]
        b["wait_s"] += c["wait"]
        b["busy_s"] += c["http"]
    for c in rows:  # time spent on a route that then failed counts against that route's bucket, not the one that answered
        if c["failover"] > 0:
            buckets[c["failed_on"]]["failover_s"] += c["failover"]
            buckets[c["failed_on"]]["failovers"] += 1

    stages: dict[str, dict] = {}
    for c in rows:
        s = stages.setdefault(c["agent"], {"calls": 0, "start": c["start"], "end": c["end"], "waits": defaultdict(float)})
        s["calls"] += 1
        s["start"], s["end"] = min(s["start"], c["start"]), max(s["end"], c["end"])
        if c["wait"] > 0:
            s["waits"][c["bucket"]] += c["wait"]
        if c["failover"] > 0:
            s["waits"][c["failed_on"]] += c["failover"]
    stage_rows = []
    for agent, s in sorted(stages.items(), key=lambda kv: kv[1]["start"]):
        top = max(s["waits"].items(), key=lambda kv: kv[1], default=(None, 0.0))
        stage_rows.append({"agent": agent, "calls": s["calls"], "start": round(s["start"], 1), "end": round(s["end"], 1),
                           "wall_s": round(s["end"] - s["start"], 1), "waited_on": top[0], "waited_s": round(top[1], 1)})

    wall = max((float(ev.get("t") or 0) for ev in result.get("trace") or []), default=0.0)
    return {
        "wall_s": round(wall, 1),
        "buckets": {k: {**v, "wait_s": round(v["wait_s"], 1), "busy_s": round(v["busy_s"], 1), "failover_s": round(v["failover_s"], 1)}
                    for k, v in sorted(buckets.items())},
        "stages": stage_rows,
    }


def format_report(rep: dict, title: str = "") -> str:
    lines = [f"{title}  wall {rep['wall_s']:.1f} s" if title else f"wall {rep['wall_s']:.1f} s", "",
             f"{'bucket':44} {'calls':>5} {'cached':>6} {'tokens':>8} {'wait s':>8} {'busy s':>8} {'failed s':>8} {'failed':>6}"]
    for k, b in rep["buckets"].items():
        tok = f"{'~' if b['estimated'] else ''}{b['tokens']:,}"
        lines.append(f"{k:44} {b['calls']:>5} {b['cached']:>6} {tok:>8} {b['wait_s']:>8.1f} {b['busy_s']:>8.1f} {b['failover_s']:>8.1f} {b['failovers']:>6}")
    lines += ["", f"{'stage':40} {'calls':>5} {'from':>7} {'to':>7} {'wall s':>7}  waited on"]
    for s in rep["stages"]:
        on = f"{s['waited_on']} ({s['waited_s']:.1f} s)" if s["waited_on"] else "-"
        lines.append(f"{s['agent'][:40]:40} {s['calls']:>5} {s['start']:>7.1f} {s['end']:>7.1f} {s['wall_s']:>7.1f}  {on}")
    return "\n".join(lines)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # agent names carry "·"
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    a = ap.parse_args()
    result = json.loads(Path(a.result).read_text(encoding="utf-8"))
    rep = report(result)
    print(json.dumps(rep, indent=1) if a.json else format_report(rep, Path(a.result).name))


if __name__ == "__main__":
    main()
