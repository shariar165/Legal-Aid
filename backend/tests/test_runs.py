"""The life of a run (spec 37): how it fails, stops, is deleted, is kept and is saved."""

import asyncio
import io
import sqlite3
import time

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from pydantic import ValidationError

from ain import api, auth, config, orchestrator
from ain.agents import ablation, council, ingestion, risk_analyst
from ain.llm import LLMError
from ain.models import Promises
from ain.orchestrator import JOBS, Job, load_result, new_job, run_pipeline, save_result
from tests.conftest import RecordingLLM
from tests.test_api import _wait
from tests.test_reading_files import TEXT, pdf, scan

SAMPLE = "migrant_my_contract.txt"


@pytest.fixture
def client():
    with TestClient(api.app) as c:
        yield c


@pytest.fixture
def blurry(monkeypatch):
    """Every document pauses for the salary check, as a poor photo does."""
    real = ingestion.build_document

    def build(*a, **kw):
        doc, facts, ex = real(*a, **kw)
        doc.ocr_used, facts.salary_confidence = True, 0.4
        return doc, facts, ex

    monkeypatch.setattr(ingestion, "build_document", build)


def _start(client, sample="control") -> str:
    r = client.post("/api/analyze", data={"sample_id": sample})
    assert r.status_code == 200, r.text
    return r.json()["job_id"]


# ------------------------------------------------------------------ failing


@pytest.mark.parametrize(("name", "data", "code"), [("scan.pdf", pdf(scan), "scan"), ("empty.txt", b" \n", "no_text"), ("cut.docx", b"PK\x03\x04", "unreadable")],
                         ids=["scan", "empty", "cut"])  # else the whole file is the test's name, which Windows cannot hold
def test_a_file_nobody_can_read_ends_with_its_own_code_and_a_plain_sentence(client, monkeypatch, tmp_path, name, data, code):
    monkeypatch.setattr(ingestion, "ocr_available", lambda: False)
    monkeypatch.setattr(ingestion, "_reader", None)
    monkeypatch.setattr(config, "OCR_CACHE_DIR", tmp_path)
    job = client.post("/api/analyze", files={"file": (name, data)}).json()["job_id"]
    s = _wait(client, job)
    assert (s["status"], s["error_code"]) == ("error", code) and "Error" not in s["error"] and s["error"].endswith(".")


def test_an_unreadable_policy_is_told_apart_from_the_contract(client):
    files = {"file": ("contract.txt", TEXT.encode()), "policy": ("policy.txt", b"  ")}
    s = _wait(client, client.post("/api/analyze", files=files).json()["job_id"])
    assert s["error_code"] == "no_text" and s["error"].startswith("The employer's policy: ")


async def test_a_run_that_fails_while_the_salary_waits_stays_failed(docs, monkeypatch, blurry):
    """The waiting salary task used to wake up later and set the job back to "running": it could never be deleted."""

    async def broken(*a, **kw):
        raise LLMError("every route failed")

    monkeypatch.setattr(risk_analyst, "run_text_rules", broken)
    job = new_job(SAMPLE)
    with pytest.raises(LLMError):
        await run_pipeline(job, (docs / SAMPLE).read_bytes(), SAMPLE, llm=RecordingLLM(), confirm_timeout=0.05)
    await asyncio.sleep(0.15)
    assert (job.status, job.error_code) == ("error", "busy") and job.events[-1].type == "error"


def test_the_comparison_answers_502_when_no_model_can_reply(client, monkeypatch, docs):
    job = client.post("/api/analyze", files={"file": ("c.txt", (docs / "control_clean.txt").read_bytes())}).json()["job_id"]
    _wait(client, job)

    async def down(*a, **kw):
        raise LLMError("no route")

    monkeypatch.setattr(ablation, "run", down)
    r = client.post(f"/api/jobs/{job}/ablation")
    assert r.status_code == 502 and "try again" in r.json()["detail"]


def test_a_failed_run_is_not_listed_as_a_saved_analysis(client):
    good = _start(client)
    _wait(client, good)
    bad = client.post("/api/analyze", files={"file": ("empty.txt", b" ")}).json()["job_id"]
    assert _wait(client, bad)["status"] == "error"
    assert [j["job_id"] for j in client.get("/api/jobs").json()] == [good]


# ------------------------------------------------------------------ the salary check


def test_the_salary_is_taken_only_while_the_run_waits_for_it(client, blurry):
    job = _start(client, "migrant_text")
    assert _wait(client, job)["status"] == "waiting"
    url = f"/api/jobs/{job}/confirm"
    for bad in ("99999999999", "9" * 400, "0", "abc", ""):
        assert client.post(url, json={"value": bad}).status_code == 422, bad
    assert client.post(url, json={"value": "RM ১,৮০০"}).json()["value"] == 1800
    assert _wait(client, job)["status"] == "done"
    late = client.post(url, json={"value": "2000"})
    assert late.status_code == 409 and client.get(f"/api/jobs/{job}/result").json()["wage"]["promised"] == 1800


def test_pay_by_the_hour_never_asks_to_confirm_a_monthly_salary(client, blurry):
    text = TEXT.replace("The basic salary is RM 1,200 per month.", "The wage is RM 8.72 per hour.")
    job = client.post("/api/analyze", files={"file": ("c.txt", text.encode())}).json()["job_id"]
    assert _wait(client, job)["status"] == "done"
    r = client.get(f"/api/jobs/{job}/result").json()
    assert r["wage"] is None and r["facts"]["pay_period"] == "hour"


# ------------------------------------------------------------------ limits


async def test_a_file_over_the_limit_is_refused_before_it_is_read():
    class Big(UploadFile):
        async def read(self, size=-1):
            pytest.fail("read into memory")

    with pytest.raises(api.HTTPException) as e:
        await api._read_upload(Big(io.BytesIO(), size=api.MAX_BYTES + 1, filename="big.pdf"))
    assert e.value.status_code == 413


def test_a_body_over_the_limit_never_reaches_the_disk(client, monkeypatch):
    big = api.app.user_middleware
    limit = next(m.kwargs["max_body"] for m in big if m.cls is auth.SecurityMiddleware)["/api/analyze"]
    assert limit > 2 * api.MAX_BYTES  # the contract and the employer's policy, both at the limit

    r = client.post("/api/analyze", content=b"x", headers={"content-length": str(limit + 1), "content-type": "multipart/form-data; boundary=b"})
    assert r.status_code == 413

    def chunks():  # no content-length: counted as it arrives
        yield b'--b\r\ncontent-disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
        for _ in range(limit // 1_000_000 + 2):
            yield b"x" * 1_000_000

    r = client.post("/api/analyze", content=chunks(), headers={"content-type": "multipart/form-data; boundary=b"})
    assert r.status_code == 413 and "too large" in r.json()["detail"]
    # a request with no file in it is far smaller: a few MB of JSON objects take hundreds once they are read
    assert client.post("/api/auth/login", content=b"x" * (auth.MAX_BODY + 1), headers={"content-type": "application/json"}).status_code == 413


def test_a_full_server_says_so_and_a_run_waiting_for_a_person_does_not_count(client, monkeypatch):
    JOBS.clear()  # other tests' runs, cut off when their client closed
    monkeypatch.setattr(api, "MAX_RUNNING", 1)
    parked = Job(id="parked000000", name="x", status="waiting")
    monkeypatch.setitem(JOBS, parked.id, parked)
    _wait(client, _start(client))
    parked.status = "running"
    r = client.post("/api/analyze", data={"sample_id": "control"})
    assert r.status_code == 503 and "try again" in r.json()["detail"]


def test_finished_runs_leave_memory_but_not_the_disk(client, monkeypatch):
    monkeypatch.setattr(orchestrator, "KEEP_FINISHED", 2)
    ids = [_start(client) for _ in range(1)]
    _wait(client, ids[0])
    for _ in range(3):
        ids.append(_start(client))
        _wait(client, ids[-1])
    assert ids[0] not in JOBS and ids[-1] in JOBS
    assert client.get(f"/api/jobs/{ids[0]}").json()["status"] == "done"
    assert client.get(f"/api/jobs/{ids[0]}/result").json()["job_id"] == ids[0]


# ------------------------------------------------------------------ deleting


def test_deleting_the_account_stops_its_run_and_nothing_is_written_back(client, blurry):
    """The run used to go on after the account was gone, and save a result nobody could ever delete."""
    client.post("/api/auth/signup", json={"email": f"gone-{time.time_ns()}@example.org", "password": "correct horse battery"})
    job_id = _start(client, "migrant_text")
    assert _wait(client, job_id)["status"] == "waiting"
    job = JOBS[job_id]
    assert client.delete("/api/auth/me").status_code == 200
    for _ in range(50):
        if job.task.done():
            break
        time.sleep(0.02)
    assert job.task.cancelled() and not orchestrator._run_path(job_id).exists()


async def test_an_answer_on_its_way_does_not_bring_a_deleted_analysis_back(docs):
    job = new_job(SAMPLE)
    r = await run_pipeline(job, (docs / SAMPLE).read_bytes(), SAMPLE, llm=RecordingLLM())
    orchestrator.delete_result(job.id)
    save_result(r)  # what a council answer does when it arrives
    assert not orchestrator._run_path(job.id).exists() and load_result(job.id) is None


# ------------------------------------------------------------------ saving


def test_two_requests_on_a_saved_analysis_keep_each_others_changes(client, monkeypatch):
    """After a restart each request read its own copy from disk: a council answer, half a minute later, wrote its old copy
    over the contract term the user had confirmed in between."""
    monkeypatch.setenv("AIN_LEDGER", "1")
    job = _start(client, "migrant_text")
    _wait(client, job)
    JOBS.pop(job)  # the server restarted
    orchestrator._open.pop(job, None)
    before = len(load_result(job).privacy.outbound_calls)
    real = council.chat

    async def slow(llm, result, *a, **kw):
        replies = await real(llm, result, *a, **kw)
        await asyncio.to_thread(orchestrator.confirm_term, load_result(job), 24)  # meanwhile, POST /term
        return replies

    monkeypatch.setattr(council, "chat", slow)
    assert client.post(f"/api/jobs/{job}/council/chat", json={"message": "Should I sign?", "members": ["happy"]}).status_code == 200
    orchestrator._open.pop(job, None)
    saved = load_result(job)
    assert saved.facts.contract_months == 24 and saved.facts.contract_months_confirmed
    assert len(saved.privacy.outbound_calls) == before + 1


def test_a_result_is_replaced_whole(client, monkeypatch):
    job = _start(client)
    _wait(client, job)
    path = orchestrator._run_path(job)
    whole = path.read_bytes()

    def full(self, target):
        raise OSError("disk full")

    monkeypatch.setattr(type(path), "replace", full)
    with pytest.raises(OSError):
        save_result(load_result(job))
    assert path.read_bytes() == whole


# ------------------------------------------------------------------ accounts


def test_password_hashes_are_computed_two_at_a_time(client, monkeypatch):
    """argon2 takes 64 MB each: ten sign-ins at once would take more memory than the hosted server has."""
    import threading

    now, most, lock = 0, 0, threading.Lock()

    class Slow:
        def verify(self, *a):
            nonlocal now, most
            with lock:
                now += 1
                most = max(most, now)
            time.sleep(0.03)
            with lock:
                now -= 1
            raise auth.VerificationError

    monkeypatch.setattr(auth, "_hasher", Slow())
    threads = [threading.Thread(target=client.post, args=("/api/auth/login",), kwargs={"json": {"email": f"x{i}@example.org", "password": "p"}}) for i in range(8)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert most == 2


def test_the_limiter_forgets_addresses_that_were_only_tried(monkeypatch):
    lim = auth.RateLimiter()
    for i in range(100):
        assert not lim.blocked(f"login-email:{i}@example.org", 5, 60)
    assert not lim._hits
    lim.hit("a")
    assert lim.blocked("a", 1, 60) and not lim.blocked("a", 1, 0) and not lim._hits  # and one whose window is over


@pytest.mark.parametrize("raw", ['{"salary_amount": 1e400}', '{"recruitment_cost_paid": Infinity}', '{"exchange_rate": {"currency": "BDT", "per": "RM", "value": 1e400}}'])
def test_an_endless_number_is_refused(raw):
    """JSON saves infinity as null, so the analysis could not be opened again."""
    with pytest.raises(ValidationError):
        Promises.model_validate_json(raw)


def test_a_mistyped_mode_stops_the_start_instead_of_spending_quota(monkeypatch):
    for good, mode in (("replay", "replay"), (" Replay ", "replay"), ("", "fake")):
        monkeypatch.setenv("AIN_LLM_MODE", good)
        assert config.llm_mode() == mode  # no key is set in the tests, so an empty value means fake
    monkeypatch.setenv("AIN_LLM_MODE", "repaly")
    with pytest.raises(config.ConfigError, match="live, replay or fake"):
        with TestClient(api.app):
            pass


def test_the_purge_of_old_guests_goes_on_after_an_error(monkeypatch):
    calls = []

    def purge():
        calls.append(1)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return []

    monkeypatch.setattr(auth, "purge_expired", purge)
    monkeypatch.setattr(api, "PURGE_EVERY_S", 0.02)
    with TestClient(api.app):
        t = time.time()
        while len(calls) < 2 and time.time() - t < 5:
            time.sleep(0.02)
    assert len(calls) >= 2
