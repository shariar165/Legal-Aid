"""warm_clean --dry lists cached fallback answers and deletes nothing; --dry --purge deletes them."""

from types import SimpleNamespace

import pytest

from ain import llm as llm_mod
from ain.models import OutboundCall
from scripts import warm_clean


class FakeCache(dict):
    def iterkeys(self):
        return iter(list(self))

    def delete(self, k):
        self.pop(k, None)


@pytest.fixture
def cache(monkeypatch):
    """A cache holding one fallback answer (k-backup) and one primary answer (k-primary); a stub pipeline reads both."""
    c = FakeCache({"k-backup": {"data": 1}, "k-primary": {"data": 2}})
    # main() swaps these module globals for its spies: registering them here makes monkeypatch put them back
    monkeypatch.setattr(llm_mod, "_get_cache", lambda: c)
    monkeypatch.setattr(llm_mod.LLM, "_record", llm_mod.LLM._record)

    async def pipeline(job, data, name, kind, mode, **kw):
        assert mode == "replay"  # --dry never goes live
        spy, llm = llm_mod._get_cache(), llm_mod.LLM(mode="replay")
        for key, fallback in (("k-backup", True), ("k-primary", False)):
            spy.get(key)
            llm._record(None, OutboundCall(agent="Bench", role="bench_a", provider="groq", model="m", chars=0, cached=True,
                                           fallback=fallback, fallback_reason="429" if fallback else None))
        return SimpleNamespace(llm_mode="replay", status="done", stats=SimpleNamespace(risks_confirmed=0), ablation=None,
                               privacy=SimpleNamespace(outbound_calls=list(llm.calls)))

    monkeypatch.setattr(warm_clean, "run_pipeline", pipeline)
    return c


def run(monkeypatch, *flags):
    monkeypatch.setattr("sys.argv", ["warm_clean", "control", *flags])
    warm_clean.main()


def test_dry_lists_the_fallbacks_and_deletes_nothing(cache, monkeypatch, capsys):
    run(monkeypatch, "--dry")
    out = capsys.readouterr().out
    assert set(cache) == {"k-backup", "k-primary"}
    assert "fallback 1x" in out and "listed 1 fallback answers; nothing deleted" in out
    assert "deleted" not in out.replace("nothing deleted", "")


def test_dry_purge_deletes_only_the_fallbacks(cache, monkeypatch, capsys):
    run(monkeypatch, "--dry", "--purge")
    assert set(cache) == {"k-primary"}
    assert "deleted 1 fallback answers from the cache" in capsys.readouterr().out


def test_purge_needs_dry(cache, monkeypatch, capsys):
    with pytest.raises(SystemExit) as e:
        run(monkeypatch, "--purge")
    assert e.value.code == 2 and "--purge goes with --dry" in capsys.readouterr().err
    assert set(cache) == {"k-backup", "k-primary"}


def test_a_run_stopped_by_the_quota_keeps_its_backup_answers(monkeypatch, capsys):
    """--keep-backups: pass 1 gets a live backup answer and deletes it to ask again; the quota then falls under the
    reserve, so there is no pass 2. The backup goes back in the cache: stopping must not leave the key empty."""
    c = FakeCache({"k-primary": {"data": 2}})
    monkeypatch.setattr(llm_mod, "_get_cache", lambda: c)
    monkeypatch.setattr(llm_mod.LLM, "_record", llm_mod.LLM._record)
    monkeypatch.setattr(llm_mod, "halt_on_quota", lambda provider: None)
    monkeypatch.setattr(llm_mod, "halted", lambda: None)
    left = iter([20, 1])
    monkeypatch.setattr(warm_clean, "quota_left", lambda: next(left))

    async def pipeline(job, data, name, kind, mode, **kw):
        assert mode == "live"
        spy, llm = llm_mod._get_cache(), llm_mod.LLM(mode="replay")
        spy["k-new"] = {"data": "backup"}  # answered live by the backup model
        llm._record(None, OutboundCall(agent="Bench", role="bench_a", provider="groq", model="m", chars=0, cached=False,
                                       fallback=True, fallback_reason="rate limited"))
        return SimpleNamespace(llm_mode="live", status="done", stats=SimpleNamespace(risks_confirmed=0), ablation=None,
                               privacy=SimpleNamespace(outbound_calls=list(llm.calls)))

    monkeypatch.setattr(warm_clean, "run_pipeline", pipeline)
    run(monkeypatch, "--keep-backups", "--reserve", "3")
    out = capsys.readouterr().out
    assert "deleted 1 fallback answers" in out and "stopping: quota reserve reached" in out
    assert "put back 1 labelled backup answers" in out
    assert c == {"k-primary": {"data": 2}, "k-new": {"data": "backup"}}


def test_without_keep_backups_a_stopped_run_puts_nothing_back(monkeypatch, capsys):
    c = FakeCache()
    monkeypatch.setattr(llm_mod, "_get_cache", lambda: c)
    monkeypatch.setattr(llm_mod.LLM, "_record", llm_mod.LLM._record)
    monkeypatch.setattr(llm_mod, "halt_on_quota", lambda provider: None)
    monkeypatch.setattr(llm_mod, "halted", lambda: None)
    left = iter([20, 1])
    monkeypatch.setattr(warm_clean, "quota_left", lambda: next(left))

    async def pipeline(job, data, name, kind, mode, **kw):
        spy, llm = llm_mod._get_cache(), llm_mod.LLM(mode="replay")
        spy["k-new"] = {"data": "backup"}
        llm._record(None, OutboundCall(agent="Bench", role="bench_a", provider="groq", model="m", chars=0, cached=False,
                                       fallback=True, fallback_reason="rate limited"))
        return SimpleNamespace(llm_mode="live", status="done", stats=SimpleNamespace(risks_confirmed=0), ablation=None,
                               privacy=SimpleNamespace(outbound_calls=list(llm.calls)))

    monkeypatch.setattr(warm_clean, "run_pipeline", pipeline)
    run(monkeypatch)
    assert c == {} and "put back" not in capsys.readouterr().out
