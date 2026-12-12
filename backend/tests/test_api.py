"""HTTP flow: analyze -> SSE trace -> (human salary check) -> result -> DOCX -> ablation."""

import io
import json
import re
import time

import pytest
from docx import Document as Docx
from fastapi.testclient import TestClient

from ain import api, config
from ain.agents import ingestion
from ain.llm import LLM, LLMError
from ain.orchestrator import DOC_CLAUSE_CHARS, DOC_CLAUSES_MAX, clip_clause
from ain.retrieval import get_corpus


@pytest.fixture
def client():
    with TestClient(api.app) as c:
        yield c


def _wait(client, job_id, timeout=60):
    t = time.time()
    while time.time() - t < timeout:
        s = client.get(f"/api/jobs/{job_id}").json()
        if s["status"] in ("done", "error", "waiting"):
            return s
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_health_and_samples(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["corpus_sections"] > 1000 and h["llm_mode"] == "fake"
    ids = {s["id"] for s in client.get("/api/samples").json()}
    assert {"migrant_text", "rmg_epz", "control"} <= ids


def test_sample_run_streams_trace_and_returns_result(client):
    job = client.post("/api/analyze", data={"sample_id": "rmg_epz"}).json()
    events = []
    with client.stream("GET", f"/api/jobs/{job['job_id']}/events") as resp:
        for line in resp.iter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:]))
            if line.startswith("event: end"):
                break
    types = [e.get("type") for e in events if "type" in e]
    assert "agent_start" in types and "claim_verified" in types and "done" in types
    assert [e["data"]["step"] for e in events if e.get("type") == "step"] == ["read", "redact", "match", "verify"]

    r = client.get(f"/api/jobs/{job['job_id']}/result").json()
    assert len(r["risks"]) >= 3 and r["memo"]["issues"]
    docx = client.get(f"/api/jobs/{job['job_id']}/memo.docx")
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    # spec 22: the product is যুক্তি · Jukti; internal ids keep `ain`
    assert 'filename="jukti-memo-' in docx.headers["content-disposition"]
    text = " ".join(par.text for par in Docx(io.BytesIO(docx.content)).paragraphs)
    assert "Jukti" in text and "Ain Copilot" not in text
    ab = client.post(f"/api/jobs/{job['job_id']}/ablation").json()
    assert ab["citations_found"] > 0 and ab["supported"] < ab["citations_found"]
    assert ab["ain_verified"] > 0

    # spec 29 step 4.1: the stream alone can draw a risk card and flip it, in Bangla, before the result exists
    found = [e for e in events if e.get("type") == "risk_found"]
    assert found
    for e in found:
        d = e["data"]
        assert {"risk_id", "severity", "origin", "clause_ids", "title_bn", "citizen_line", "category"} <= set(d)
        assert d["title_bn"] and set(d["citizen_line"]) == {"en", "bn"}
    risk_ids = {e["data"]["risk_id"] for e in found}
    claims = [e for e in events if e.get("type") in ("claim_verified", "claim_partial", "claim_dropped")]
    assert claims and all(e["data"]["risk_id"] in risk_ids | {"P"} for e in claims)  # P: the procedural claims
    by_agent = {e["agent"]: e["data"].get("agent_bn") for e in events if e.get("agent")}
    assert by_agent["Adversarial Counsel"] == "বিপক্ষের আইনজীবী" and by_agent["Citation Verifier"] == "আইনি সূত্র যাচাই"
    assert all(bn for bn in by_agent.values()), {a for a, bn in by_agent.items() if not bn}  # every agent has a fixed label



@pytest.mark.parametrize(
    ("error", "code"),
    [(LLMError("every route failed"), "busy"), (TimeoutError(), "busy"),
     (ingestion.OcrUnavailable("Photo reading (OCR) is not installed on this server."), "ocr_unavailable"),
     (ValueError("boom"), "failed")],
)
def test_a_failed_run_carries_a_stable_code(client, monkeypatch, error, code):
    """Spec 29 step 1.4: the UI picks its message from `code`; the raw text stays for the details and the log."""
    from ain.agents import router

    async def broken(*a, **kw):
        raise error

    monkeypatch.setattr(router, "refine_facts", broken)
    job = client.post("/api/analyze", data={"sample_id": "control"}).json()["job_id"]
    events, end, ended = [], None, False
    with client.stream("GET", f"/api/jobs/{job}/events") as resp:
        for line in resp.iter_lines():
            if line.startswith("event: end"):
                ended = True
            elif line.startswith("data:"):
                if ended:
                    end = json.loads(line[5:])
                    break
                events.append(json.loads(line[5:]))
    [err] = [e for e in events if e.get("type") == "error"]
    assert err["data"]["code"] == code and err["message"]
    assert end == {"status": "error", "error": err["message"], "code": code}
    status = client.get(f"/api/jobs/{job}").json()
    assert status["status"] == "error" and status["error_code"] == code


def test_upload_and_bad_inputs(client, docs):
    data = (docs / "control_clean.txt").read_bytes()
    ok = client.post("/api/analyze", files={"file": ("contract.txt", data, "text/plain")})
    assert ok.status_code == 200
    assert _wait(client, ok.json()["job_id"])["status"] == "done"
    assert client.post("/api/analyze", files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 415
    assert client.post("/api/analyze").status_code == 400
    assert client.get("/api/jobs/nope/result").status_code == 404
    assert client.get("/api/corpus/BD-CONTRACT-1872-s27").json()["section"] == "27"


def test_llm_mode_can_lower_but_never_raise_the_server_mode(client, monkeypatch):
    # the test server runs fake (conftest): a client cannot force replay or live calls through the form field
    for mode in ("live", "replay"):
        r = client.post("/api/analyze", data={"sample_id": "control", "llm_mode": mode})
        assert r.status_code == 403 and "fake mode" in r.json()["detail"]
    ok = client.post("/api/analyze", data={"sample_id": "control", "llm_mode": "fake"})
    assert ok.status_code == 200 and _wait(client, ok.json()["job_id"])["status"] == "done"
    # a result saved by an earlier live run (ablation, /promises/verify) runs in the server's mode now
    assert config.allowed_mode("live") == "fake"
    monkeypatch.setenv("AIN_LLM_MODE", "replay")
    assert [config.allowed_mode(m) for m in ("live", "replay", "fake", None)] == ["replay", "replay", "fake", "replay"]
    monkeypatch.setenv("AIN_LLM_MODE", "live")
    assert [config.allowed_mode(m) for m in ("live", "replay", "fake", None)] == ["live", "replay", "fake", "live"]


def test_countries_and_destination_override(client):
    listed = client.get("/api/countries").json()
    assert {c["code"] for c in listed} >= {"SA", "AE", "MY", "QA", "OM", "KW", "SG", "BH"}
    assert all(c["supported"] and c["help"]["bn"] for c in listed)
    text = b"EMPLOYMENT CONTRACT\n\n1. Salary. A basic salary of 1,000 per month.\n\n2. Recruiting agency fees are paid by the worker."
    bad = client.post("/api/analyze", data={"destination_country": "Atlantis"}, files={"file": ("c.txt", text, "text/plain")})
    assert bad.status_code == 400
    job = client.post("/api/analyze", data={"destination_country": "QA"}, files={"file": ("c.txt", text, "text/plain")}).json()
    assert _wait(client, job["job_id"])["status"] == "done"
    r = client.get(f"/api/jobs/{job['job_id']}/result").json()
    assert r["destination"]["code"] == "QA" and r["destination"]["supported"]
    assert "qa_labour" in {p["pack"] for p in r["route"]["packs"]}


def test_blurry_salary_waits_for_human_confirmation(client, docs, monkeypatch):
    real = ingestion.build_document

    def blurry(data, filename, source_kind=None, ocr_lines=None):
        doc, facts, ex = real(data, filename, source_kind, ocr_lines)
        doc.ocr_used = True
        facts.salary_confidence = 0.42
        return doc, facts, ex

    monkeypatch.setattr(ingestion, "build_document", blurry)
    job = client.post("/api/analyze", data={"sample_id": "migrant_text"}).json()["job_id"]
    assert _wait(client, job)["status"] == "waiting"
    assert client.get(f"/api/jobs/{job}/result").status_code == 409
    assert client.post(f"/api/jobs/{job}/confirm", json={"field": "salary", "value": "১,৮০০"}).json()["value"] == 1800
    assert _wait(client, job)["status"] == "done"
    r = client.get(f"/api/jobs/{job}/result").json()
    assert r["wage"]["promised"] == 1800 and r["wage"]["confirmed_by_user"] is True
    assert not r["wage"]["below_minimum"]


def test_council_members_and_chat(client):
    ms = client.get("/api/council").json()
    assert [m["name"] for m in ms] == ["Sunny", "Regal", "Grey"]

    job = client.post("/api/analyze", data={"sample_id": "rmg_epz"}).json()["job_id"]
    assert _wait(client, job)["status"] == "done"
    r = client.get(f"/api/jobs/{job}/result").json()
    benched = next(k for k in r["risks"] if k["bench"])
    assert {o["persona"] for o in benched["bench"]["opinions"]} == {"happy", "proud", "gloomy"}
    calls_before = len(r["privacy"]["outbound_calls"])

    url = f"/api/jobs/{job}/council/chat"
    all3 = client.post(url, json={"message": "Should I sign?", "members": ["happy", "proud", "gloomy"], "risk_id": benched["id"]})
    assert all3.status_code == 200 and [x["name"] for x in all3.json()["replies"]] == ["Sunny", "Regal", "Grey"]
    one = client.post(url, json={"message": "And you?", "members": ["proud"], "history": [{"speaker": "user", "text": "Should I sign?"}]})
    assert one.status_code == 200 and len(one.json()["replies"]) == 1
    after = client.get(f"/api/jobs/{job}/result").json()["privacy"]["outbound_calls"]
    assert len(after) == calls_before + 4 and all(c["agent"].startswith("LLM Council") for c in after[calls_before:])

    pii = client.post(url, json={"message": "Call me on 01712345678", "members": ["happy"]})
    assert pii.status_code == 422 and "personal identifiers" in pii.json()["detail"]
    assert client.post(url, json={"message": "hi", "members": ["angry"]}).status_code == 422
    assert client.post(url, json={"message": "hi", "members": ["happy"], "risk_id": "R99"}).status_code == 404
    assert client.post("/api/jobs/nope/council/chat", json={"message": "hi", "members": ["happy"]}).status_code == 404

    # deliberation: round 2 + Chief Justice ruling, in Bangla
    first = all3.json()["replies"]
    d = client.post(
        f"/api/jobs/{job}/council/deliberate",
        json={"message": "Should I sign?", "replies": first, "risk_id": benched["id"], "language": "bn"},
    )
    assert d.status_code == 200
    body = d.json()
    assert [x["member"] for x in body["rebuttals"]] == ["happy", "proud", "gloomy"] and all(x["round"] == 2 for x in body["rebuttals"])
    assert body["ruling"]["agreement"] in ("unanimous", "majority", "split") and body["ruling"]["next_step"]
    deliberate = f"/api/jobs/{job}/council/deliberate"
    assert client.post(deliberate, json={"message": "x", "replies": first[:1]}).status_code == 422
    leak = [dict(first[0], text="Call 01712345678"), *first[1:]]
    assert client.post(deliberate, json={"message": "x", "replies": leak}).status_code == 422


def test_every_new_event_reaches_the_stream_for_the_epz_sample(client, monkeypatch):
    # fake mode never reaches _post, so nothing rate-limits it: fire the real emitter once (its waits are covered in test_llm_routing)
    real = LLM.json
    fired = []

    async def once(self, **kw):
        if not fired:
            fired.append(True)
            self._rate_wait(3.0, config.provider("groq"), "openai/gpt-oss-120b")
        return await real(self, **kw)

    monkeypatch.setattr(LLM, "json", once)
    job = client.post("/api/analyze", data={"sample_id": "rmg_epz"}).json()
    events = []
    with client.stream("GET", f"/api/jobs/{job['job_id']}/events") as resp:
        for line in resp.iter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:]))
            if line.startswith("event: end"):
                break
    of = lambda t: [e for e in events if e.get("type") == t]  # noqa: E731

    risks = client.get(f"/api/jobs/{job['job_id']}/result").json()["risks"]
    found = of("risk_found")
    assert found and {e["data"]["risk_id"] for e in found} == {r["id"] for r in risks}
    by_id = {r["id"]: r for r in risks}
    assert all(e["data"]["clause_ids"] == by_id[e["data"]["risk_id"]]["clause_ids"] for e in found)

    opinions = of("bench_opinion")
    ruled = {e["data"]["claim_id"] for e in of("bench_ruling")}
    assert ruled and {e["data"]["claim_id"] for e in opinions} == ruled
    for claim in ruled:
        assert sorted(e["data"]["persona"] for e in opinions if e["data"]["claim_id"] == claim) == ["gloomy", "happy", "proud"]
    assert all({"persona", "verdict", "severity", "model", "claim_id"} <= set(e["data"]) for e in opinions)

    [wait] = of("rate_wait")
    assert wait["data"] == {"seconds": 3.0, "provider": "groq", "model": "openai/gpt-oss-120b"}

    # spec 34.7, the Case Room: the corpus size, the contract as the models saw it, and each claim before its verdict
    result = client.get(f"/api/jobs/{job['job_id']}/result").json()
    [start] = of("start")
    assert start["data"]["corpus_sections"] == len(get_corpus().sections) and start["data"]["filename"]
    [doc] = of("document")
    served = result["document"]["clauses"]
    assert [c["id"] for c in doc["data"]["clauses"]] == [c["id"] for c in served][:DOC_CLAUSES_MAX]
    assert all(c["text"] == clip_clause(s["text"]) for c, s in zip(doc["data"]["clauses"], served))
    assert doc["data"]["identifiers"] > 0 and any(re.search(r"\[[A-Z]+_\d+\]", c["text"]) for c in doc["data"]["clauses"])
    queued = [c for e in of("claims_queued") for c in e["data"]["claims"]]
    verdicts = [e for e in events if e.get("type") in ("claim_verified", "claim_partial", "claim_dropped")]
    assert sorted(c["claim_id"] for c in queued) == sorted({e["data"]["claim_id"] for e in verdicts})
    assert all(c["label"] and c["risk_id"] != "P" for c in queued)
    assert all(e["data"]["label"] for e in of("citation_rejected"))
    pos = {c["claim_id"]: i for i, e in enumerate(events) if e.get("type") == "claims_queued" for c in e["data"]["claims"]}
    assert all(pos[e["data"]["claim_id"]] < events.index(e) for e in verdicts)


def test_the_council_answers_502_when_no_model_can_reply(client, monkeypatch):
    job = client.post("/api/analyze", data={"sample_id": "rmg_epz"}).json()["job_id"]
    assert _wait(client, job)["status"] == "done"

    async def down(self, **kw):
        raise LLMError("every route failed")

    monkeypatch.setattr(LLM, "json", down)
    r = client.post(f"/api/jobs/{job}/council/chat", json={"message": "Should I sign?", "members": ["happy"]})
    assert r.status_code == 502 and "try again" in r.json()["detail"]


def test_a_long_clause_is_cut_after_a_whole_word():
    """Spec 35 (#54): the Case Room's contract never ends mid-word or mid-placeholder."""
    text = "The worker [NAME_1] shall serve the employer " + "faithfully and " * 40
    out = clip_clause(text)
    assert len(out) <= DOC_CLAUSE_CHARS and out.endswith("…")
    assert text.startswith(out[:-1]) and text[len(out) - 1] == " "  # the next char after the cut is a space
    for limit in range(12, 60):  # wherever the limit falls, the placeholder is whole or absent
        cut = clip_clause(text, limit)
        assert cut.endswith("…") and len(cut) <= limit and ("[NAME" not in cut or "[NAME_1]" in cut)
    assert clip_clause("short clause") == "short clause"
