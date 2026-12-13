"""Warm a demo sample (as POST /api/analyze builds it, flag from AIN_LEDGER) so that every answer in the cache comes
from the configured model. A fallback answer, whether read from the cache or just given live, is deleted after the
pass, and the next pass asks the configured model again. Stops when a pass has no fallback, after --passes, or when
OpenRouter's free quota left falls under --reserve. Prints counts only, never a key.

--keep-backups warms only what the cache misses: an answer cached before this run is kept even when it is a
labelled backup, and a backup given live is deleted and asked again on every pass but the last, which keeps it,
so a replay server still has an answer (it says which model gave it). A run that stops early (quota reserve, a
quota halt, an error) puts back the backups its passes deleted for every key a later pass did not answer, so
stopping on the quota never leaves a key empty that a backup had filled.

--dry is a replay pass that only lists the cached fallback answers: it deletes nothing. --dry --purge also deletes
them, so the next live warm asks the configured model again. (A live warm needs no --purge: deleting a fallback and
asking again is what it does.)

  python -m scripts.warm_clean <sample_id> [--passes 3] [--reserve 6] [--keep-backups]
  AIN_LLM_MODE=replay python -m scripts.warm_clean <sample_id> --dry            # list cached fallbacks, no network
  AIN_LLM_MODE=replay python -m scripts.warm_clean <sample_id> --dry --purge    # ... and delete them
"""
import argparse
import asyncio
import collections
import json
import time

import httpx

from ain import api, config
from ain import llm as llm_mod
from ain.models import Promises
from ain.orchestrator import new_job, run_pipeline


def quota_left() -> int:
    prov = config.provider("openrouter")
    r = httpx.get(f"{prov.base_url}/key", headers={"Authorization": f"Bearer {prov.api_key}"}, timeout=30)
    q = r.json()["data"].get("free_model_daily_requests") or {}
    return int(q.get("remaining", 0))


def save_comparison(sample_id: str, ab) -> None:
    """demo/comparisons.json: the numbers Counsel's start page shows before anyone runs a sample (api.sample_comparisons)."""
    data = api.sample_comparisons()
    data[sample_id] = ab.model_dump(include={"plain_model", "citations_found", "checkable", "supported", "wrong", "fabricated",
                                             "outside_corpus", "ain_citations", "ain_verified"})
    api.COMPARISONS_FILE.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"   wrote the comparison to {api.COMPARISONS_FILE.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sample_id"); ap.add_argument("--passes", type=int, default=3); ap.add_argument("--reserve", type=int, default=6)
    ap.add_argument("--dry", action="store_true", help="replay mode: list cached fallback answers, call nothing, delete nothing")
    ap.add_argument("--purge", action="store_true", help="with --dry: also delete the fallback answers it lists")
    ap.add_argument("--keep-backups", action="store_true", help="keep cached answers; keep live backup answers on the last pass")
    a = ap.parse_args()
    if a.purge and not a.dry:
        ap.error("--purge goes with --dry: a live warm already deletes each fallback answer and asks again")

    # Spy on the cache to learn which key each answer came from, and on _record to see which answers were fallbacks.
    cache = llm_mod._get_cache()
    last = {"key": None}
    before = set(cache.iterkeys()) if a.keep_backups else set()  # answers cached before this run

    class Spy:
        def get(self, k, default=None):
            v = cache.get(k, default)
            if v is not None: last["key"] = k
            return v

        def __setitem__(self, k, v):
            cache[k] = v; last["key"] = k

    llm_mod._get_cache = lambda: Spy()
    bad: dict[str, str] = {}
    spare: dict = {}  # --keep-backups: the backup answers a pass deleted to ask again, put back if no answer replaced them
    orig_record = llm_mod.LLM._record

    def record(self, info, call):
        if call.fallback and last["key"]:
            bad[last["key"]] = f"{call.role}:{call.provider}/{call.model}{' cached' if call.cached else ' live'}:{call.fallback_reason}"
        return orig_record(self, info, call)

    llm_mod.LLM._record = record

    s = next(x for x in api.SAMPLES if x["id"] == a.sample_id)
    name = s["file"]; data = (config.DEMO_DIR / "docs" / name).read_bytes()
    kind = "sample" if s["kind"] == "text" else None
    told = Promises.model_validate_json((config.DEMO_DIR / "promises" / s["promises_file"]).read_text(encoding="utf-8")) if "promises_file" in s and config.ledger_enabled() else None
    policy = ((config.DEMO_DIR / "docs" / s["policy_file"]).read_bytes(), s["policy_file"]) if "policy_file" in s else None
    if not a.dry:
        llm_mod.halt_on_quota("openrouter")

    async def one_pass(n):
        bad.clear(); t = time.time()

        def purge() -> list[str]:  # also when a pass stops on the quota, so a resumed run does not take its backups as cached
            drop = [k for k in bad if k not in before and not (a.keep_backups and n == a.passes)]
            if a.dry and not a.purge:  # a dry pass only lists
                if drop: print(f"   listed {len(drop)} fallback answers; nothing deleted (add --purge to delete them)")
                return []
            if a.keep_backups and len(drop) < len(bad): print(f"   kept {len(bad) - len(drop)} labelled backup answers")
            for k in drop:
                if a.keep_backups and (v := cache.get(k)) is not None: spare[k] = v
                cache.delete(k)
            if drop: print(f"   deleted {len(drop)} fallback answers from the cache")
            return drop

        try:
            # compare=True: the plain-chatbot comparison is warmed too, as a sample run shows it at once (spec 29 step 5.4)
            r = await run_pipeline(new_job(name), data, name, kind, "replay" if a.dry else "live", confirm_timeout=1, policy=policy, promises=told,
                                   compare=True)
        except BaseException:
            purge(); raise
        calls = r.privacy.outbound_calls
        print(f"pass {n}: {r.llm_mode} status={getattr(r, 'status', '')} risks={r.stats.risks_confirmed} calls={len(calls)} cached={sum(c.cached for c in calls)} "
              f"live={sum(not c.cached for c in calls)} fallback={sum(c.fallback for c in calls)} recorded={sum(c.recorded for c in calls)} halted={llm_mod.halted()} {time.time()-t:.0f}s")
        for why, k in sorted(collections.Counter(bad.values()).items()): print(f"   fallback {k}x {why}")
        drop = purge()
        ab = r.ablation
        if ab: print(f"   comparison: plain chatbot {ab.supported} of {ab.checkable} checkable right; Jukti {ab.ain_verified} of {ab.ain_citations} verified")
        if ab and not drop and not a.dry and not llm_mod.halted():  # only a clean live pass speaks for the sample
            save_comparison(a.sample_id, ab)
        return len(drop)

    async def run():
        print(f"== {a.sample_id} ({name}) ledger={config.ledger_enabled()} promises={told is not None} policy={policy is not None}")
        for n in range(1, a.passes + 1):
            if not a.dry:
                left = quota_left(); print(f"   openrouter free requests left: {left}")
                if left < a.reserve: print("   stopping: quota reserve reached"); return
            if await one_pass(n) == 0 or a.dry or llm_mod.halted(): return

    def restore() -> None:
        back = {k: v for k, v in spare.items() if k not in cache}
        for k, v in back.items(): cache[k] = v
        if back: print(f"   put back {len(back)} labelled backup answers that no later pass replaced")

    try:
        asyncio.run(run())
    finally:
        restore()


if __name__ == "__main__":
    main()
