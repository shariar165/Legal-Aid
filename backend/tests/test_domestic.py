"""Spec 33 step 1.2: a domestic-work contract is a second regime switch. Saudi Labor Law Art. 7 excludes domestic
workers, so a Saudi housemaid contract routes the Regulation for Domestic Workers (pack sa_domestic) and the Labor Law is
switched off with Art. 7's quote, as an EPZ switches off the Labour Act."""

import pytest

from ain import countries
from ain.agents import calculator, ingestion
from ain.agents.ingestion import build_document
from ain.agents.router import decide
from ain.agents.verifier import verify_claim
from ain.models import Claim, Deduction, DocFacts
from tests.conftest import RecordingLLM

DOMESTIC = "migrant_sa_domestic.txt"


def _doc(docs, name):
    doc, facts, _ = build_document((docs / name).read_bytes(), name)
    return doc, facts, decide(facts, doc.text.lower())


def test_a_saudi_housemaid_contract_switches_the_labor_law_off(docs, corpus):
    doc, facts, route = _doc(docs, DOMESTIC)
    assert facts.is_domestic and facts.destination_country == "Saudi Arabia"
    assert "sa_domestic" in route.pack_ids and "sa_labour" not in route.pack_ids
    assert [p.pack for p in route.excluded] == ["sa_labour"]
    reason = route.excluded[0].reason
    assert reason.startswith("Switched OFF:") and "Art. 7" in reason and "Domestic workers and those considered as such" in reason
    assert "Domestic workers and those considered as such" in corpus.get("SA-LABOR-2005-a7").text  # the quote is the law's
    assert route.regime_note and "অনুচ্ছেদ ৭" in route.regime_note.bn and "ধারা" not in route.regime_note.bn
    assert route.regime_link and route.regime_link.startswith("https://www.hrsd.gov.sa/bn/")
    assert facts.fact_clauses["domestic"] in {c.id for c in doc.clauses}


def test_a_saudi_construction_contract_routes_as_before(docs):
    _, facts, route = _doc(docs, "migrant_sa_contract.txt")
    assert not facts.is_domestic
    assert "sa_labour" in route.pack_ids and "sa_domestic" not in route.pack_ids
    assert route.excluded == [] and route.regime_note is None and route.regime_link is None


@pytest.mark.parametrize("name", ["migrant_my_contract.txt", "migrant_sa_contract.txt", "rmg_dhaka_epz.txt", "long_migrant_msa.txt",
                                  "control_clean.txt", "employer_policy_sample.txt"])
def test_no_other_demo_document_reads_as_domestic_work(docs, name):
    _, facts, route = _doc(docs, name)
    assert not facts.is_domestic and route.regime_note is None


@pytest.mark.parametrize("text, domestic", [
    ("The Worker is employed as a housemaid in the household.", True),
    ("Position: House Maid", True),
    ("The Employee shall work as a domestic worker.", True),
    ("He is engaged as a private driver for the family.", True),
    ("কর্মী একজন গৃহকর্মী হিসাবে নিযুক্ত হইবেন।", True),
    ("The Worker is not a domestic worker and works at the Employer's factory.", False),
    ("The Employer pays a family allowance of SAR 200 a month.", False),
    ("Position: Kitchen Helper at the site canteen.", False),
    ("The Employer is the head of household of the residence.", False),  # a household employer alone never counts
])
def test_the_detector_reads_the_occupation_only(text, domestic):
    doc, facts, _ = build_document(text.encode("utf-8"), "t.txt")
    assert ingestion.extract_facts(doc.text, doc.clauses).is_domestic is domestic


def test_a_country_without_a_domestic_law_keeps_its_pack_and_says_so():
    facts = DocFacts(doc_type="employment", destination_country="United Arab Emirates", is_domestic=True)
    route = decide(facts, "housemaid contract dubai recruiting agency")
    assert "ae_labour" in route.pack_ids and route.excluded == []
    assert route.regime_note and "not in our corpus yet" in route.regime_note.en and route.regime_note.bn
    assert route.regime_link is None


def test_the_destination_names_the_law_that_was_checked():
    """Every screen reads the destination's law: a housemaid's must not say the Labor Law was checked."""
    d = countries.destination("Saudi Arabia", True)
    assert d.law == d.regime.en == "Saudi Domestic Workers Regulation (2024)" and "গৃহকর্মী" in d.regime.bn
    assert countries.destination("Saudi Arabia").regime is None and "Labor Law" in countries.destination("Saudi Arabia").law
    assert countries.destination("United Arab Emirates", True).regime is None  # its domestic law is not in the corpus


def test_the_domestic_route_caps_deductions_at_a_quarter(docs):
    _, facts, route = _doc(docs, DOMESTIC)
    w = calculator.compute(facts, route)
    assert w.deduction_cap_pct == 25 and w.cap_citation == "SA-DOMESTIC-2024-a20"
    assert w.pct_deducted > 25 and w.over_cap
    # the same deductions on a construction contract are under the Labor Law's half
    plain = facts.model_copy(update={"is_domestic": False})
    w2 = calculator.compute(plain, decide(plain, "construction"))
    assert w2.deduction_cap_pct == 50 and not w2.over_cap


def test_the_domestic_hours_limit_has_no_weekly_figure():
    sa = next(c for c in countries.load_countries() if c.code == "SA")
    assert countries.figure(sa, "hours_limit", {"sa_domestic"})["day"] == 10
    assert countries.figure(sa, "hours_limit", {"sa_labour"})["day"] == 8
    assert countries.figure(sa, "min_wage", {"sa_domestic"}) is None
    f = DocFacts(destination_country="Saudi Arabia", is_domestic=True, hours_per_day=14, hours_per_week=98, deductions=[Deduction(label="x", amount=1)])
    from ain.agents.risk_analyst import run_fact_check

    finding = run_fact_check("hours_over_limit", f, None, {"sa_domestic"})
    assert finding and "14 hours a day (the limit is 10)" in finding and "a week" not in finding


async def test_a_labor_law_citation_fails_gate_1_on_a_domestic_contract(docs, corpus):
    _, _, route = _doc(docs, DOMESTIC)
    bad = Claim(id="T1", risk_id="R1", proposition="The employer bears the recruitment costs.", citation_id="SA-LABOR-2005-a40")
    v = await verify_claim(RecordingLLM(), corpus, route, bad, None, False)
    assert v.verdict == "dropped" and v.gates[0].status == "fail" and "Art. 7" in v.gates[0].detail
    good = Claim(id="T2", risk_id="R1", proposition="The domestic employer covers the recruitment costs.", citation_id="SA-DOMESTIC-2024-a15")
    assert (await verify_claim(RecordingLLM(), corpus, route, good, None, False)).gates[0].status == "pass"
