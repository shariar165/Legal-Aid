"""An outage must never read as good news (spec 37): what a run could not check is said, or the run stops (offline)."""

import io
import json

import pytest
from docx import Document as Docx
from fastapi.testclient import TestClient

from ain import api, law_alerts, mcp_server
from ain.agents import ablation
from ain.export import memo_docx
from ain.llm import LLM, LLMError, MalformedAnswer
from ain.models import Section
from ain.orchestrator import Job, load_result, new_job, run_pipeline
from ain.retrieval import get_corpus
from tests.conftest import RecordingLLM
from tests.test_law_alerts import _cited, _run, _swap, alerts_on  # noqa: F401 - a fixture
from tests.test_malformed_output import Unusable

MY = "migrant_my_contract.txt"
JUDGES = ("entailment", "bench")


@pytest.fixture
def client():
    with TestClient(api.app) as c:
        yield c


class NoJudgeFor(RecordingLLM):
    """The judges answer, except about one section."""

    def __init__(self, section: Section):
        super().__init__()
        self.text = section.text[:200]

    async def json(self, *, task, user, **kw):
        if task.startswith(JUDGES) and self.text in user:
            raise LLMError("every route failed")
        return await super().json(task=task, user=user, **kw)


async def _review(docs, llm, name=MY, **kw):
    return await run_pipeline(new_job(name), (docs / name).read_bytes(), name, llm=llm, **kw)


async def test_with_no_judge_at_all_the_run_stops_instead_of_finding_nothing(docs):
    """It used to end with "No serious danger was found" over a contract that keeps the passport and half the pay."""
    job: Job = new_job(MY)
    with pytest.raises(LLMError, match="No judge model"):
        await run_pipeline(job, (docs / MY).read_bytes(), MY, llm=Unusable(JUDGES, error=LLMError))
    assert (job.status, job.error_code, job.result) == ("error", "busy", None)


async def test_a_risk_no_judge_could_check_is_counted_and_never_shown_as_checked(docs):
    whole = await _review(docs, RecordingLLM())
    alone = next(k for k in whole.risks if k.status != "dropped" and len({v.claim.citation_id for v in whole.ledger if v.claim.risk_id == k.id}) == 1)
    section = next(v.section for v in whole.ledger if v.claim.risk_id == alone.id)
    r = await _review(docs, NoJudgeFor(section))
    out = next(k for k in r.risks if k.title.en == alone.title.en)
    assert out.status == "dropped" and any(k.status != "dropped" for k in r.risks)
    assert len(r.unfinished) == 1 and "could not be checked against the law" in r.unfinished[0].en and "সই করার আগে" in r.unfinished[0].bn
    assert out.title.en in " ".join(r.memo.caveats) and out.title.en not in " ".join(i.heading for i in r.memo.issues)
    lines = [p.text for p in Docx(io.BytesIO(memo_docx(r))).paragraphs]
    assert lines.index("This review is not complete.") < lines.index("Risks at a glance")


async def test_a_second_review_that_could_not_run_is_said(docs):
    r = await _review(docs, Unusable(("adversary",), error=LLMError))
    assert [n.en for n in r.unfinished] == [r.memo.caveats[0]] and "second review" in r.memo.caveats[0]


class FirstGroundingFails(RecordingLLM):
    async def json(self, *, task, user, **kw):
        if task == "adversary_ground" and user.count("HYPOTHESIS ") > 1:
            raise LLMError("every route failed")
        return await super().json(task=task, user=user, **kw)


async def test_a_batch_that_was_asked_again_and_answered_leaves_no_notice(docs):
    sa = "migrant_sa_contract.txt"  # its two hypotheses are grounded in one call
    whole, r = await _review(docs, RecordingLLM(), sa), await _review(docs, FirstGroundingFails(), sa)
    assert any("retry" in e.data for e in r.trace) and r.unfinished == []
    assert {k.title.en for k in r.risks} == {k.title.en for k in whole.risks}


async def test_nothing_found_by_half_a_check_is_not_no_danger(docs):
    clean = "control_clean.txt"
    assert (await _review(docs, RecordingLLM(), clean)).citizen.cards[0].lines[0].en == "No serious danger was found."
    r = await _review(docs, Unusable(("adversary",), error=LLMError), clean)
    assert r.citizen.cards[0].lines[0].en == "No serious danger was found so far, but the check is not finished."


@pytest.mark.parametrize("error", [LLMError, MalformedAnswer])
async def test_a_policy_nobody_could_compare_is_not_zero_contradictions(docs, error):
    policy = (b"Employer policy. 1. Workers pay no recruitment fee. 2. Workers keep their passports themselves.", "policy.txt")
    r = await _review(docs, Unusable(("policy_check",), error=error), policy=policy)
    assert r.memo.issues and not any(k.origin == "policy" for k in r.risks)
    assert "policy could not be compared" in r.unfinished[0].en
    assert not any("0 contradiction" in e.message for e in r.trace)


async def test_a_whole_run_has_nothing_to_add(docs):
    r = await _review(docs, RecordingLLM())
    assert r.unfinished == [] and r.memo.caveats[0].startswith("Decision support")


def test_a_promise_gap_stays_pending_when_no_judge_answers(client, monkeypatch):
    monkeypatch.setenv("AIN_LEDGER", "1")
    job = _run(client)
    assert client.post(f"/api/jobs/{job}/promises", json={"salary_amount": 2000, "salary_currency": "RM"}).json()["pending_risks"]
    before = load_result(job).model_dump_json()
    with monkeypatch.context() as m:
        m.setattr(LLM, "json", _no_judge(LLM.json))
        assert client.post(f"/api/jobs/{job}/promises/verify").status_code == 502
    assert load_result(job).model_dump_json() == before
    assert client.post(f"/api/jobs/{job}/promises/verify").json()["pending_risks"] == []


def test_a_recheck_no_judge_answers_withdraws_nothing(client, monkeypatch, alerts_on):  # noqa: F811
    job = _run(client)
    cid = _cited(job)[0]
    _swap(monkeypatch, cid, text=get_corpus().get(cid).text + " (amended)")
    law_alerts.scan()
    before = load_result(job).model_dump_json()
    with monkeypatch.context() as m:
        m.setattr(LLM, "json", _no_judge(LLM.json))
        assert client.post(f"/api/jobs/{job}/reverify").status_code == 502
    assert load_result(job).model_dump_json() == before
    assert client.get(f"/api/jobs/{job}").json()["law_changed"]  # the notice stays until the re-check has run


def _no_judge(real):
    async def answer(self, *, task, **kw):
        if task.startswith(JUDGES):
            raise LLMError("every route failed")
        return await real(self, task=task, **kw)

    return answer


async def test_a_chatbot_is_not_called_wrong_when_nobody_judged_it(docs):
    r = await _review(docs, RecordingLLM())
    with pytest.raises(LLMError, match="chatbot"):
        await ablation.run(Unusable(("entailment",), error=LLMError), get_corpus(), r)


async def test_the_tool_server_passes_the_notice_on(monkeypatch):
    real = LLM.json

    async def answer(self, *, task, **kw):
        if task.startswith("adversary"):
            raise LLMError("every route failed")
        return await real(self, task=task, **kw)

    monkeypatch.setattr(LLM, "json", answer)
    out = await mcp_server.analyze_contract("EMPLOYMENT CONTRACT. Work in Selangor, Malaysia. Salary RM 1,200 per month. The Employer keeps the passport.")
    assert out["risks"] and "second review" in json.dumps(out["unfinished"])
