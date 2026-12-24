"""Clause numbers in sentences (spec 37): people read the contract's own numbers, never our ids. The council's answers are
renamed in the browser with the same rules (web/scripts/check/labels.test.mjs has the same cases)."""

import io
import re

import pytest
from docx import Document as Docx

from ain import naming
from ain.agents import adversary
from ain.export import memo_docx
from ain.models import Clause
from ain.orchestrator import new_job, run_pipeline
from tests.conftest import RecordingLLM


def doc(*texts: str) -> dict:
    return naming.clause_numbers([Clause(id=f"C{i + 1}", index=i, text=t, start=0, end=0) for i, t in enumerate(texts)])


PLAIN = doc("EMPLOYMENT CONTRACT", "1. Position. x", "2. Salary. x", "3. Deductions. x", "4. Passport. x")
PARTS = doc("PART A - SUPPLY AGREEMENT", "1. Products. x", "7. Non-Compete. x", "PART B - LETTER", "1. Appointment. x")


@pytest.mark.parametrize(
    ("numbers", "text", "want"),
    [
        (PLAIN, "Clause C5: “4. Passport.”", "Clause 4: “4. Passport.”"),
        (PLAIN, "The two terms (C4 and C5) together", "The two terms (clauses 3 and 4) together"),
        (PLAIN, "under C3, the worker", "under clause 2, the worker"),
        (PLAIN, "Clauses C3, C4 and C5 interact", "Clauses 2, 3 and 4 interact"),
        (PLAIN, "C1 and C5", "the opening part and clause 4"),
        (PLAIN, "Clause C1 names the parties", "The opening part names the parties"),
        (PLAIN, "ধারা C5 অনুযায়ী", "ধারা ৪ অনুযায়ী"),
        (PLAIN, "C5 ধারায় লেখা আছে", "৪ নম্বর ধারায় লেখা আছে"),
        (PLAIN, "Clause C99 is missing", "Clause C99 is missing"),
        (PLAIN, "ILO C29 · Protocol P29 · C95 · C181", "ILO C29 · Protocol P29 · C95 · C181"),
        (PLAIN, "ILO-C029-a2", "ILO-C029-a2"),
        (PARTS, "Clause C3", "Clause 7"),
        (PARTS, "(C2 and C5)", "(clauses 1 (Part A) and 1 (Part B))"),
        (PARTS, "Clause C4", "Part B"),
    ],
)
def test_our_ids_become_the_contracts_numbers(numbers, text, want):
    assert naming.with_clause_numbers(text, numbers) == want


def test_a_convention_number_is_a_clause_only_after_the_word():
    numbers = doc(*(f"{i}. x" for i in range(1, 31)))
    assert naming.with_clause_numbers("Clause C29 breaks C29, C95 and C181", numbers) == "Clause 29 breaks C29, C95 and C181"


def test_numbering_follows_the_contract_through_schedules_and_cut_clauses():
    numbers = doc("PART 4 - PAY", "4.4 Deductions. x", "the rest of the same clause", "SCHEDULE 4 - CODE", "4.4 Smoking. x", "4.10 Drugs. x")
    assert list(numbers.values()) == [(None, ("Part", "4")), ("4.4", ("Part", "4")), ("4.4", ("Part", "4")), (None, ("Schedule", "4")), ("4.4", ("Schedule", "4")), ("4.10", None)]
    assert doc("No numbers here", "nor here") == {"C1": ("1", None), "C2": ("2", None)}
    assert doc("১. এক", "২। দুই")["C2"] == ("2", None)


async def test_the_result_and_the_word_memo_carry_no_internal_id(docs):
    name = "migrant_my_contract.txt"
    r = await run_pipeline(new_job(name), (docs / name).read_bytes(), name, llm=RecordingLLM())
    before = r.model_dump_json()
    read = naming.for_reading(r)
    passport = next(k for k in read.risks if k.rule_id == "PB-PASSPORT")
    assert passport.finding.startswith("Clause 4: “4. Passport.") and passport.clause_ids == ["C5"]  # the id fields stay
    assert r.model_dump_json() == before  # and the saved result keeps its ids: the council's prompts are built from it

    ids = {c.id for c in r.document.clauses}
    text = "\n".join(p.text for p in Docx(io.BytesIO(memo_docx(r))).paragraphs)
    assert "Clause 4: “4. Passport." in text and not any(f"lause {i}" in text or f"({i})" in text for i in ids)


def _ground(role: str, user: str) -> dict:
    """Keeps every hypothesis, resting on the first section it was offered."""
    parts = re.split(r"^HYPOTHESIS (\S+):", user, flags=re.M)[1:]
    return {"risks": [{"key": k, "keep": True, "claims": [{"citation_id": re.search(r"<([\w-]+)>", body).group(1), "proposition": "p"}]}
                      for k, body in zip(parts[::2], parts[1::2])]}


async def test_the_epz_note_is_only_for_an_epz_contract(docs):
    """Every regime conflict used to say the clause cannot be performed under Bangladesh's EPZ regime, in a Saudi contract too."""
    clash = {"key": "h1", "title_en": "A term the local law voids", "title_bn": "x", "category": "regime_conflict", "severity": "medium", "clause_ids": ["C5"],
             "finding": "The clause cannot be performed there.", "why_non_obvious": "x", "queries": ["end of service award waiver", "worker complaint right"]}
    notes = {}
    for name in ("rmg_dhaka_epz.txt", "migrant_sa_contract.txt"):
        llm = RecordingLLM(overrides={"adversary_hypotheses": {"hypotheses": [clash]}, "adversary_ground": _ground})
        r = await run_pipeline(new_job(name), (docs / name).read_bytes(), name, llm=llm)
        [risk] = [k for k in r.risks if k.category == "regime_conflict"]
        notes[name] = risk.clash
    assert notes == {"rmg_dhaka_epz.txt": adversary.EPZ_CLASH, "migrant_sa_contract.txt": None}
