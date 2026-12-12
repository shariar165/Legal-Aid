"""Replay-miss check (spec 33 step 1.1): run every sample against the warmed cache the way the deployed server does, and
report per sample what a visitor would cost: the answers the cache lacks (misses), the cached backup answers
(fallbacks), and a hash of every search's results and of every call. Quota-free and writes nothing.

Run it with the deployed server's flags (Railway: AIN_LEDGER=1, AIN_DENSE=0). A corpus, retrieval or prompt change is
checked with this, before and after: the fake prompt-hash report cannot see a change that moves only a live query's
search results, as the Adversary's grounding queries are the model's own words.

  AIN_LLM_MODE=replay AIN_LEDGER=1 AIN_DENSE=0 python -m scripts.replay_check --out before.json
  AIN_LLM_MODE=replay AIN_LEDGER=1 AIN_DENSE=0 python -m scripts.replay_check --out after.json --against before.json
  ... migrant_sa rmg_epz                      # only these samples
On Railway AIN_LLM_MODE is unset and the keys are set, so each miss reported here is a live call there.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from collections import Counter
from pathlib import Path

from ain import api, config, orchestrator, retrieval
from ain import llm as llm_mod
from ain.models import Promises

_calls: list = []
_searches: list = []


def _spy() -> None:
    orchestrator.save_result = lambda r: None  # a check, not a run: nothing is saved
    record, search = llm_mod.LLM._record, retrieval.Corpus.search

    def spy_record(self, info, call):
        _calls.append(call)
        return record(self, info, call)

    def spy_search(self, query, packs=None, k=8, include_repealed=True):
        r = search(self, query, packs, k, include_repealed)
        _searches.append([query, sorted(packs or []), [(sec.citation_id, round(score, 12)) for sec, score in r]])
        return r

    llm_mod.LLM._record, retrieval.Corpus.search = spy_record, spy_search


def _digest(x) -> str:
    return hashlib.sha256(json.dumps(x, ensure_ascii=False).encode()).hexdigest()[:12]


async def check(s: dict) -> dict:
    name = s["file"]
    data = (config.DEMO_DIR / "docs" / name).read_bytes()
    told = (Promises.model_validate_json((config.DEMO_DIR / "promises" / s["promises_file"]).read_text(encoding="utf-8"))
            if "promises_file" in s and config.ledger_enabled() else None)
    policy = ((config.DEMO_DIR / "docs" / s["policy_file"]).read_bytes(), s["policy_file"]) if "policy_file" in s else None
    _calls.clear(), _searches.clear()
    await orchestrator.run_pipeline(orchestrator.new_job(name), data, name, "sample" if s["kind"] == "text" else None, "replay",
                                    confirm_timeout=1, policy=policy, promises=told, compare=True)
    miss = Counter(f"{c.role}/{c.task}" for c in _calls if c.provider == "fake")  # replay answers a miss with the offline answer
    backup = Counter(f"{c.role}/{c.task}:{c.model}" for c in _calls if c.fallback)
    return {"searches": len(_searches), "search_hash": _digest(_searches), "calls": len(_calls),
            "calls_hash": _digest(sorted(f"{c.role}/{c.task}/{c.provider}/{c.model}/{c.cached}" for c in _calls)),
            "misses": sum(miss.values()), "fallbacks": sum(backup.values()), "miss": dict(miss), "fallback": dict(backup)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("samples", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--against")
    a = ap.parse_args()
    if config.llm_mode() != "replay":
        ap.error("run with AIN_LLM_MODE=replay (and the deployed server's AIN_LEDGER / AIN_DENSE)")
    _spy()
    print(f"ledger={config.ledger_enabled()} dense={config.dense_enabled()} bm25_pinned={retrieval.BM25_PIN.exists()}")
    report = {}
    for s in api.SAMPLES:
        if a.samples and s["id"] not in a.samples:
            continue
        r = report[s["id"]] = asyncio.run(check(s))
        print(f"{s['id']:18} searches {r['searches']:3} #{r['search_hash']}  calls {r['calls']:4} #{r['calls_hash']}  "
              f"misses {r['misses']:3}  fallbacks {r['fallbacks']:2}  {r['miss'] or ''} {r['fallback'] or ''}")
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    if a.against:
        before = json.loads(Path(a.against).read_text(encoding="utf-8"))
        for sid, r in report.items():
            print(f"{sid:18} {'unchanged' if before.get(sid) == r else 'CHANGED'}")


if __name__ == "__main__":
    main()
