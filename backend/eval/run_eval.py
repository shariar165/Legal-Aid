"""Evaluation harness: recall / precision against the gold set, citation validity, drop rate,
latency, and the plain-LLM ablation.

    python -m eval.run_eval                 (fake, or replay if AIN_LLM_MODE=replay: never a live call by default)
    python -m eval.run_eval --live          (live when AIN_LLM_MODE / keys say live; AIN_EVAL_LIVE=1 does the same)
    python -m eval.run_eval --live --stop-on-quota (live, over several days: stop when OpenRouter's free quota runs out)

A live run spends the free daily quota, so it must be asked for: with AIN_LLM_MODE=live (or keys and no mode) and
neither --live nor AIN_EVAL_LIVE=1, the run is fake and says so in one line.
    python -m eval.run_eval --doc migrant_my_contract.txt   (only these gold documents; last_eval.json is left as it is)

With --stop-on-quota no call goes to a backup model once OpenRouter's daily quota is used up: that answer would be cached
and reused on every later run, so the eval would partly test the backup. The document in progress is dropped, not
scored, and the run exits 2 without writing last_eval.json. Run it again the next day: every answer already given is
read from the cache at no cost.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

import yaml

from ain import config
from ain import llm as llm_mod
from ain.agents import ablation
from ain.llm import LLM
from ain.orchestrator import new_job, run_pipeline
from ain.retrieval import get_corpus

GOLD = config.BACKEND / "eval" / "gold.yaml"


def _match(expect: dict, risk) -> bool:
    if "rule" in expect:
        return risk.rule_id == expect["rule"]
    if not set(expect.get("clauses", ())) <= set(risk.clause_ids):  # anchored on the clauses it must be about
        return False
    title = (risk.title.en + " " + risk.title.bn + " " + risk.finding).lower()
    return any(k.lower() in title for k in expect["keywords"])


async def evaluate(stop_on_quota: bool = False, only: list[str] | None = None) -> dict:
    gold = yaml.safe_load(GOLD.read_text(encoding="utf-8"))
    if only:
        unknown = set(only) - set(gold)
        assert not unknown, f"not in the gold set: {', '.join(sorted(unknown))}"
        gold = {k: v for k, v in gold.items() if k in only}
    corpus = get_corpus()
    if stop_on_quota:
        llm_mod.halt_on_quota("openrouter")
    rows = []
    for name, spec in gold.items():
        data = (config.DEMO_DIR / "docs" / name).read_bytes()
        t = time.time()
        try:
            r = await run_pipeline(new_job(name), data, name, confirm_timeout=0.1)
            live = [k for k in r.risks if k.status != "dropped"]
            ab = await ablation.run(LLM(mode=r.llm_mode), corpus, r) if live else None
        except Exception:  # QuotaHalt, or whatever an agent made of it; anything else is a real failure
            if not llm_mod.halted():
                raise
        # an agent may have caught the halt and carried on without that answer, so ask the LLM layer, not the exception
        if llm_mod.halted():
            return {"results": rows, "incomplete": f"{llm_mod.halted()}'s daily quota ran out during {name}"}
        secs = time.time() - t
        expected = spec.get("expect", [])
        found = sum(any(_match(e, k) for k in live) for e in expected)
        correct = sum(any(_match(e, k) for e in expected) for k in live)
        memo_cites = [c for i in r.memo.issues for c in i.citation_ids]
        ok = {v.claim.citation_id for v in r.ledger if v.verdict in ("verified", "partial")}
        valid = sum(c in corpus and c in ok for c in memo_cites)
        checks = []
        for c in spec.get("must_cite", []):
            checks.append((f"cites {c}", c in memo_cites))
        for p in spec.get("must_not_cite_prefix", []):
            checks.append((f"never relies on {p}", not any(c.startswith(p) for c in memo_cites)))
        adv = sum(k.origin == "adversary" for k in live)
        if "min_adversary" in spec:
            checks.append((f">= {spec['min_adversary']} off-playbook risks", adv >= spec["min_adversary"]))
        rows.append(
            {
                "document": name,
                "risks_confirmed": len(live),
                "adversary_risks": adv,
                # Adversary hypotheses dropped in code because they only restated a playbook risk or rule
                "restated": sum(e.type == "hypothesis_dropped" for e in r.trace),
                "recall": round(found / len(expected), 3) if expected else None,
                "precision": round(correct / len(live), 3) if live else (1.0 if not expected else 0.0),
                "memo_citations": len(memo_cites),
                "citation_validity": round(valid / len(memo_cites), 3) if memo_cites else None,
                "claims": r.stats.claims,
                "dropped": r.stats.dropped,
                "drop_rate": round(r.stats.dropped / r.stats.claims, 3) if r.stats.claims else 0.0,
                "bench_dissents": sum(1 for k in live if k.bench and k.bench.human_review),
                "seconds": round(secs, 2),
                "llm_calls": r.stats.llm_calls,
                "checks": {k: v for k, v in checks},
                "ablation_plain_supported": f"{ab.supported}/{ab.citations_found}" if ab else None,
                "mode": r.llm_mode,
            }
        )
    return {"results": rows, "incomplete": None}


def guard_live(live: bool) -> str:
    """Run live only when asked: a live setup without --live or AIN_EVAL_LIVE=1 runs fake. Returns the mode used."""
    mode = config.llm_mode()
    if mode == "live" and not (live or os.getenv("AIN_EVAL_LIVE") == "1"):
        os.environ["AIN_LLM_MODE"] = "fake"
        print("eval: live mode is set, but neither --live nor AIN_EVAL_LIVE=1 was given, so this run is fake (no model calls).")
        return "fake"
    return mode


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", action="store_true", help="allow live model calls (spends the free quota); AIN_EVAL_LIVE=1 does the same")
    ap.add_argument("--stop-on-quota", action="store_true", help="stop when OpenRouter's daily quota runs out instead of answering on a backup")
    ap.add_argument("--doc", action="append", help="run only this gold document (repeatable); the full report is not overwritten")
    args = ap.parse_args()
    guard_live(args.live)
    out = asyncio.run(evaluate(args.stop_on_quota, args.doc))
    print(f"{'document':<28}{'risks':>6}{'adv':>5}{'rest':>5}{'recall':>8}{'prec':>7}{'cite-ok':>9}{'drop':>7}{'secs':>8}  plain-LLM")
    for r in out["results"]:
        fmt = lambda x: "-" if x is None else f"{x:.0%}" if isinstance(x, float) else str(x)  # noqa: E731
        print(f"{r['document']:<28}{r['risks_confirmed']:>6}{r['adversary_risks']:>5}{r['restated']:>5}{fmt(r['recall']):>8}{fmt(r['precision']):>7}"
              f"{fmt(r['citation_validity']):>9}{fmt(r['drop_rate']):>7}{r['seconds']:>8}  {r['ablation_plain_supported'] or '-'}")
        for k, v in r["checks"].items():
            print(f"    {'PASS' if v else 'FAIL'}  {k}")
    if out["incomplete"]:
        print(f"INCOMPLETE: {out['incomplete']}. {len(out['results'])} of the gold documents scored; run again after the "
              "quota resets (UTC midnight): cached answers cost nothing. last_eval.json was not written.")
        sys.exit(2)
    if args.doc:  # a partial run must not replace the full report that /api/metrics shows
        (config.BACKEND / "eval" / "last_eval.subset.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        return
    (config.BACKEND / "eval" / "last_eval.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
