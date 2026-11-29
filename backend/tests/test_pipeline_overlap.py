"""Verify while the Adversary runs (spec 29 step 4.2): the same prompts, the same result, less waiting."""

import asyncio
import time

import pytest

from ain import config
from ain.orchestrator import new_job, run_pipeline
from scripts.prompt_hashes import HashingLLM


class SlowLLM(HashingLLM):
    """Fake answers that take time, the reasoner (the Adversary) longest, as live."""

    async def json(self, *, role, **kw):
        await asyncio.sleep(0.15 if role == "reasoner" else 0.05)
        return await super().json(role=role, **kw)


async def _run(docs, name, overlap, monkeypatch, llm_cls=HashingLLM):
    monkeypatch.setattr(config, "overlap_verify", lambda: overlap)
    llm = llm_cls()
    t = time.perf_counter()
    r = await run_pipeline(new_job(name), (docs / name).read_bytes(), name, "sample", "fake", llm=llm)
    return r, sorted(llm.prompt_hashes), time.perf_counter() - t


@pytest.mark.parametrize("name", ["rmg_dhaka_epz.txt", "migrant_my_contract.txt"])
async def test_the_overlap_changes_no_prompt_and_no_result(docs, monkeypatch, name):
    off, off_hashes, _ = await _run(docs, name, False, monkeypatch)
    on, on_hashes, _ = await _run(docs, name, True, monkeypatch)
    assert on_hashes == off_hashes  # cache keys stay the same
    assert [(v.claim.id, v.claim.citation_id, v.verdict) for v in on.ledger] == [(v.claim.id, v.claim.citation_id, v.verdict) for v in off.ledger]
    assert [(r.id, r.severity, r.status) for r in on.risks] == [(r.id, r.severity, r.status) for r in off.risks]
    assert on.memo.model_dump() == off.memo.model_dump()


async def test_the_overlap_saves_time_when_calls_take_time(docs, monkeypatch):
    name = "migrant_my_contract.txt"
    _, _, off = await _run(docs, name, False, monkeypatch, SlowLLM)
    _, _, on = await _run(docs, name, True, monkeypatch, SlowLLM)
    print(f"slow fake LLM: {off:.2f}s without the overlap, {on:.2f}s with it")
    assert on < off
