"""Law-change alerts (spec 32): the citation index, the scan, re-verify, the s.46 demo rebuild and the flag."""

import hashlib
import time
import unicodedata

import pytest
from fastapi.testclient import TestClient

from ain import api, auth, config, law_alerts
from ain.agents import verifier
from ain.models import Claim, GateResult, Section, Verification
from ain.orchestrator import load_result, save_result
from ain.retrieval import get_corpus

S46 = "BD-LABOUR-2006-s46"


@pytest.fixture
def alerts_on(monkeypatch):
    monkeypatch.setattr(config, "alerts_enabled", lambda: True)


@pytest.fixture
def client():
    with TestClient(api.app) as c:
        yield c


def _wait(client, job_id, timeout=60):
    t = time.time()
    while time.time() - t < timeout:
        s = client.get(f"/api/jobs/{job_id}").json()
        if s["status"] in ("done", "error"):
            return s
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def _run(client, sample="migrant_text") -> str:
    job = client.post("/api/analyze", data={"sample_id": sample}).json()["job_id"]
    assert _wait(client, job)["status"] == "done"
    return job


def _rows(job):
    return {r["citation_id"]: r["text_hash"] for r in auth.indexed_citations() if r["job_id"] == job}


def _changes(job):
    return [(c["citation_id"], c["source"]) for c in auth.law_changes(job)]


def _swap(monkeypatch, cid, **update):
    """Replace one corpus record for the test, as a rebuilt corpus would."""
    corpus = get_corpus()
    monkeypatch.setitem(corpus.by_id, cid, corpus.by_id[cid].model_copy(update=update))


def _cited(job):
    r = load_result(job)
    return sorted({v.claim.citation_id for v in r.ledger if v.section is not None})


# ---------------------------------------------------------------- index


def test_a_run_indexes_each_cited_section_once_and_a_resave_upserts(client):
    job = _run(client)
    cited = _cited(job)
    assert cited and sorted(_rows(job)) == cited
    r = load_result(job)
    save_result(r)
    save_result(r)
    assert sorted(_rows(job)) == cited  # no duplicates


def test_deleting_a_job_a_user_or_an_old_guest_leaves_nothing(client):
    gone = []
    job = _run(client)
    auth.add_law_change(job, _cited(job)[0], "corpus")
    auth.forget_job(job)
    gone.append(job)

    job2 = _run(client)
    auth.add_law_change(job2, _cited(job2)[0], "corpus")
    with auth._db() as conn:
        uid = conn.execute("SELECT user_id FROM jobs WHERE job_id = ?", (job2,)).fetchone()[0]
    auth.delete_user(uid)
    gone.append(job2)

    with TestClient(api.app) as other:
        job3 = _run(other)
        auth.add_law_change(job3, _cited(job3)[0], "corpus")
        auth.purge_expired(now=time.time() + auth.GUEST_TTL + 1)
        gone.append(job3)

    idx = {r["job_id"] for r in auth.indexed_citations()}
    changes = {k[0] for k in auth.law_change_keys()}
    assert not (set(gone) & idx) and not (set(gone) & changes)


def test_a_job_without_a_jobs_row_is_not_indexed(client):
    job = _run(client)
    r = load_result(job).model_copy(update={"job_id": "evalrun0000"})
    law_alerts.index(r)
    assert not any(x["job_id"] == "evalrun0000" for x in auth.indexed_citations())


def test_backfill_indexes_saved_results_and_twice_is_harmless(client):
    job = _run(client)
    with auth._db() as conn:
        conn.execute("DELETE FROM job_citations")
    assert law_alerts.backfill() >= 1 and sorted(_rows(job)) == _cited(job)
    law_alerts.backfill()
    assert sorted(_rows(job)) == _cited(job)


# ---------------------------------------------------------------- scan


def test_scan_flags_only_the_jobs_that_cite_a_changed_section(client, monkeypatch):
    job = _run(client)
    other = _run(client, "rmg_epz")
    law_alerts.scan()
    assert _changes(job) == [] and _changes(other) == []  # an unchanged corpus flags nothing

    cid = next(c for c in _cited(job) if c not in _cited(other))
    corpus = get_corpus()
    _swap(monkeypatch, cid, text=corpus.get(cid).text + " (amended)")
    assert law_alerts.scan() >= 1  # other tests' jobs may cite it too
    assert _changes(job) == [(cid, "corpus")] and _changes(other) == []
    assert law_alerts.scan() == 0  # already flagged


def test_nfc_or_whitespace_differences_do_not_flag(client, monkeypatch):
    job = _run(client)
    corpus = get_corpus()
    bn = next(c for c in _cited(job) if corpus.get(c).lang == "bn") if any(corpus.get(c).lang == "bn" for c in _cited(job)) else _cited(job)[0]
    text = corpus.get(bn).text
    _swap(monkeypatch, bn, text="  " + unicodedata.normalize("NFD", text).replace(" ", "  \n") + " ")
    assert law_alerts.scan() == 0 and _changes(job) == []


@pytest.mark.parametrize("how", ["repealed", "missing"])
def test_a_repealed_or_missing_section_flags(client, monkeypatch, how):
    job = _run(client)
    cid = _cited(job)[0]
    if how == "repealed":
        _swap(monkeypatch, cid, status="repealed")
    else:
        monkeypatch.delitem(get_corpus().by_id, cid)
    law_alerts.scan()
    assert (cid, "corpus") in _changes(job)


def test_a_corpus_that_goes_back_clears_its_flag(client, monkeypatch):
    job = _run(client)
    cid = _cited(job)[0]
    with monkeypatch.context() as m:
        _swap(m, cid, text="changed")
        law_alerts.scan()
        assert _changes(job)
    law_alerts.scan()
    assert _changes(job) == []


def test_upstream_rows_are_written_and_reverify_skips_them(client, alerts_on):
    job = _run(client)
    cid = _cited(job)[0]
    assert law_alerts.mark_upstream([cid]) >= 1
    assert _changes(job) == [(cid, "upstream")]
    st = client.get(f"/api/jobs/{job}").json()
    assert [c["source"] for c in st["law_changed"]] == ["upstream"]
    assert client.post(f"/api/jobs/{job}/reverify").status_code == 409  # nothing a re-check can settle


def test_a_recheck_after_the_rebuild_also_settles_the_upstream_row(client, monkeypatch, alerts_on):
    """bdlaws moved, then our corpus was rebuilt: the banner must not go on saying our copy is not updated yet."""
    job = _run(client)
    cid, other = _cited(job)[:2]
    law_alerts.mark_upstream([cid, other])
    _swap(monkeypatch, cid, text=get_corpus().get(cid).text + " (amended)")
    law_alerts.scan()
    assert (cid, "corpus") in _changes(job) and (cid, "upstream") in _changes(job)
    assert client.post(f"/api/jobs/{job}/reverify").status_code == 200
    assert _changes(job) == [(other, "upstream")]  # still waiting for its own rebuild


# ---------------------------------------------------------------- API + re-verify


def test_flag_off_adds_no_fields_and_the_routes_404(client, monkeypatch):
    assert config.alerts_enabled() is False  # the shipped default
    job = _run(client)
    cid = _cited(job)[0]
    _swap(monkeypatch, cid, text="changed")
    law_alerts.scan()
    assert _changes(job)  # the index and the scan still run
    assert client.get(f"/api/jobs/{job}").json()["law_changed"] == []
    assert all(j["law_changed"] == 0 for j in client.get("/api/jobs").json())
    assert client.get(f"/api/jobs/{job}/law-diff/{cid}").status_code == 404
    assert client.post(f"/api/jobs/{job}/reverify").status_code == 404


def test_the_banner_fields_the_diff_and_a_reverify_of_only_the_changed_claims(client, monkeypatch, alerts_on):
    job = _run(client)
    before = load_result(job).model_copy(deep=True)  # load_result hands back the live job's object
    cid = _cited(job)[0]
    old_text = get_corpus().get(cid).text
    _swap(monkeypatch, cid, text=old_text + " (amended)")
    law_alerts.scan()

    st = client.get(f"/api/jobs/{job}").json()
    assert [(c["citation_id"], c["source"]) for c in st["law_changed"]] == [(cid, "corpus")]
    assert st["law_changed"][0]["name"]["en"]
    listed = next(j for j in client.get("/api/jobs").json() if j["job_id"] == job)
    assert listed["law_changed"] == 1

    diff = client.get(f"/api/jobs/{job}/law-diff/{cid}").json()
    assert diff["old"]["text"] == old_text and diff["new"]["text"] == old_text + " (amended)" and diff["sources"] == ["corpus"]
    assert client.get(f"/api/jobs/{job}/law-diff/NOT-CITED").status_code == 404

    seen = []
    real = verifier.verify_claim

    async def counting(llm, corpus, route, c, *a, **kw):
        seen.append(c.citation_id)
        return await real(llm, corpus, route, c, *a, **kw)

    monkeypatch.setattr(verifier, "verify_claim", counting)
    r = client.post(f"/api/jobs/{job}/reverify")
    assert r.status_code == 200, r.text
    n = sum(v.claim.citation_id == cid for v in before.ledger)
    assert seen == [cid] * n  # only the touched claims
    after = r.json()
    assert after["reverified_at"] and after["trace"][-1]["type"] == "reverified"
    assert after["trace"][-1]["data"]["citations"] == [cid]
    untouched = [v for v in before.ledger if v.claim.citation_id != cid]
    assert [v.model_dump() for v in untouched] == [v.model_dump() for v in load_result(job).ledger if v.claim.citation_id != cid]
    assert _changes(job) == [] and law_alerts.scan() == 0  # cleared, and the hashes now describe today's text
    assert client.get(f"/api/jobs/{job}").json()["law_changed"] == []


def test_a_claim_the_new_text_no_longer_supports_is_dropped_and_its_risk_withdrawn(client, monkeypatch, alerts_on):
    job = _run(client)
    r0 = load_result(job).model_copy(deep=True)
    # a risk all of whose claims cite one section
    risk = next(k for k in r0.risks if k.status != "dropped"
                and len({v.claim.citation_id for v in r0.ledger if v.claim.risk_id == k.id}) == 1
                and any(v.claim.risk_id == k.id for v in r0.ledger))
    cid = next(v.claim.citation_id for v in r0.ledger if v.claim.risk_id == risk.id)
    _swap(monkeypatch, cid, text="This section now says nothing about the matter.")
    law_alerts.scan()
    after = client.post(f"/api/jobs/{job}/reverify").json()
    mine = [v for v in after["ledger"] if v["claim"]["citation_id"] == cid]
    assert mine and all(v["verdict"] == "dropped" for v in mine)
    assert next(k for k in after["risks"] if k["id"] == risk.id)["status"] == "dropped"
    assert set(after["reverified_claims"]) == {v.claim.id for v in r0.ledger if v.claim.citation_id == cid and v.verdict != "dropped"}
    assert after["stats"]["risks_confirmed"] == sum(k["status"] != "dropped" for k in after["risks"])


def test_a_guest_gets_429_after_ten_rechecks_and_a_stranger_404(client, monkeypatch, alerts_on):
    job = _run(client)
    cid = _cited(job)[0]

    async def stub(r, llm):
        auth.add_law_change(r.job_id, cid, "corpus")  # stays checkable
        return r

    auth.add_law_change(job, cid, "corpus")
    monkeypatch.setattr(api, "reverify", stub)
    for _ in range(auth.GUEST_CALLS["reverify"]):
        assert client.post(f"/api/jobs/{job}/reverify").status_code == 200
    assert client.post(f"/api/jobs/{job}/reverify").status_code == 429
    with TestClient(api.app) as stranger:
        assert stranger.post(f"/api/jobs/{job}/reverify").status_code == 404
        assert stranger.get(f"/api/jobs/{job}/law-diff/{cid}").status_code == 404


# ---------------------------------------------------------------- the s.46 demo


def _s46():
    return get_corpus().get(S46)


def test_rebuild_before_on_the_real_s46_record():
    s = _s46()
    old = law_alerts.rebuild_before(s)
    assert old is not None
    notes = [law_alerts._NOTE.search(unicodedata.normalize("NFC", n)) for n in s.amendment_notes]
    assert len(notes) == 3
    for m in notes:
        assert m["old"] in old
    assert "৬০ (ষাট) দিন" not in old and "প্রসূতিকে" not in old and "[" not in old
    outside = law_alerts._BRACKET.split(s.text)[::2]  # the text between the brackets is untouched
    pos = 0
    for part in outside:
        i = old.find(part, pos)
        assert i >= 0
        pos = i + len(part)


@pytest.mark.parametrize("change", ["one_note_missing", "extra_bracket", "mismatch", "no_notes"])
def test_rebuild_before_refuses_anything_but_an_exact_pairing(change):
    s = _s46()
    if change == "one_note_missing":
        s = s.model_copy(update={"amendment_notes": s.amendment_notes[:2]})
    elif change == "extra_bracket":
        s = s.model_copy(update={"text": s.text + " [অতিরিক্ত]"})
    elif change == "mismatch":
        s = s.model_copy(update={"text": s.text.replace("[প্রসূতিকে]", "[শ্রমিককে]")})
    else:
        s = s.model_copy(update={"amendment_notes": []})
    assert law_alerts.rebuild_before(s) is None


def _job_citing_s46(client) -> str:
    """No sample cites s.46 in fake mode, so add one verified claim to a real saved job."""
    job = _run(client)
    r = load_result(job)
    risk = r.risks[0]
    c = Claim(id="c-s46", risk_id=risk.id, proposition="Maternity benefit.", citation_id=S46)
    r.ledger.append(Verification(claim=c, gates=[GateResult(gate="existence", status="pass", detail="ok")], verdict="verified", section=_s46()))
    save_result(r)
    return job


def test_the_demo_command_needs_yes_and_writes_a_labelled_rebuilt_change(client, alerts_on, capsys):
    corpus_file = config.BACKEND / "corpus" / "processed" / "corpus.jsonl"
    digest = hashlib.sha256(corpus_file.read_bytes()).hexdigest()
    job = _job_citing_s46(client)

    assert law_alerts.demo(S46, job, yes=False) is None
    assert _changes(job) == [] and "dry run" in capsys.readouterr().out

    assert law_alerts.demo(S46, job, yes=True) == "demo_rebuilt"
    assert _changes(job) == [(S46, "demo_rebuilt")]
    law_alerts.scan()
    assert _changes(job) == [(S46, "demo_rebuilt")]  # the scan doesn't add a second row for it
    diff = client.get(f"/api/jobs/{job}/law-diff/{S46}").json()
    assert diff["old"]["text"] == law_alerts.rebuild_before(_s46()) and diff["new"]["text"] == _s46().text
    assert diff["new"]["amendment_notes"] == _s46().amendment_notes
    assert hashlib.sha256(corpus_file.read_bytes()).hexdigest() == digest  # the corpus is untouched

    after = client.post(f"/api/jobs/{job}/reverify").json()  # the 4 gates against today's s.46, as for a real change
    assert any(v["claim"]["citation_id"] == S46 and v["section"]["text"] == _s46().text for v in after["ledger"])
    assert _changes(job) == []


def test_the_demo_falls_back_to_a_plain_simulation(client, monkeypatch, alerts_on):
    job = _job_citing_s46(client)
    _swap(monkeypatch, S46, amendment_notes=_s46().amendment_notes[:1])
    assert law_alerts.demo(S46, job, yes=True) == "demo_simulated"
    assert _changes(job) == [(S46, "demo_simulated")]
    snap = next(v.section for v in load_result(job).ledger if v.claim.citation_id == S46)
    assert snap.text == get_corpus().get(S46).text  # nothing rebuilt


def test_no_api_route_reaches_the_demo():
    paths = [getattr(r, "path", "") for r in api.app.routes]
    assert not any("demo" in p or "simulat" in p for p in paths)


def test_section_hash_covers_status_and_first_note():
    s = Section(citation_id="X-1", jurisdiction="BD", act_key="X", act="x", act_en="x", year=2000, section="1", heading="h",
                text="t", lang="en", url="u", act_url="u", source="s", retrieved_at="2026-01-01")
    h = law_alerts.section_hash(s)
    assert h != law_alerts.section_hash(s.model_copy(update={"status": "repealed"}))
    assert h != law_alerts.section_hash(s.model_copy(update={"amendment_notes": ["n"]}))
    assert h == law_alerts.section_hash(s.model_copy(update={"text": " t \n"}))
