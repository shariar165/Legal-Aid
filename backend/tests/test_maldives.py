"""Maldives, the ninth destination (spec 33 step 2.1): detection, currency, a weekly-only hours limit, and the law it cites."""

import pytest

from ain import countries, coverage
from ain.agents import bench, calculator
from ain.agents.ingestion import build_document, extract_facts, segment
from ain.agents.risk_analyst import run_fact_check
from ain.agents.router import decide
from ain.agents.verifier import gate_currency
from ain.models import Deduction, DocFacts, PackDecision, RouteDecision

ROUTE = RouteDecision(packs=[PackDecision(pack="mv_employment", label="MV", reason="t")])


@pytest.mark.parametrize(
    "text",
    [
        "The worker will be employed in the Maldives.",
        "Place of work: a resort near Malé",
        "Place of work: Male', Republic of Maldives",
        "Place of work: Hulhumale, Phase 2",
        "কর্মস্থল: মালদ্বীপের একটি নির্মাণ প্রতিষ্ঠান",
        "কর্মী হুলহুমালেতে কাজ করবেন",
    ],
)
def test_detects_the_maldives_in_english_and_bangla(text):
    assert countries.detect(text).code == "MV"


@pytest.mark.parametrize("text", ["Sex: Male. Age: 27.", "Two male workers share a room.", "কর্মীর নাম: আব্দুল মালেক", "চালানে মালের পরিমাণ লেখা আছে"])
def test_the_word_male_and_the_name_malek_are_not_the_maldives(text):
    assert countries.detect(text) is None


def test_money_in_rufiyaa_and_rf_never_matches_inside_a_word():
    for text, amount in [("2. Salary. Basic salary of MVR 6,000 per month.", 6000), ("2. Salary. The monthly wage is 5,500 rufiyaa.", 5500),
                         ("2. Salary. Basic wage Rf 4,800 per month.", 4800)]:
        f = extract_facts(text, segment(text))
        assert (f.salary_amount, f.salary_currency) == (amount, "MVR"), text
    text = "2. Salary. See surf 3 and perf 12; the salary is SAR 1,500."
    f = extract_facts(text, segment(text))
    assert (f.salary_amount, f.salary_currency) == (1500, "SAR")


def test_the_weekly_limit_works_without_a_daily_one():
    packs = {"mv_employment"}
    assert run_fact_check("hours_over_limit", DocFacts(hours_per_day=12), None, packs) is None  # s.33 leaves the day to regulations
    assert run_fact_check("hours_over_limit", DocFacts(hours_per_day=8, hours_per_week=48), None, packs) is None
    over = run_fact_check("hours_over_limit", DocFacts(hours_per_day=10, hours_per_week=60), None, packs)
    assert "60 hours a week (the limit is 48)" in over and "hours a day" not in over


def test_the_cap_is_one_third_and_there_is_no_minimum_wage_for_migrants():
    def wage(amount):
        return calculator.compute(DocFacts(salary_amount=6000, salary_currency="MVR", deductions=[Deduction(label="room", amount=amount)]), ROUTE)

    assert not wage(2000).over_cap and wage(2200).over_cap
    assert wage(2000).minimum_wage is None and wage(2000).cap_citation == "MV-EA-2008-s55"
    cells = {d["code"]: d for d in coverage.report()["destinations"]}["MV"]
    assert cells["cells"]["PB-MIN-WAGE"]["status"] == "n/a"
    assert cells["sections"] >= 8 and sum(c["status"] == "ok" for c in cells["cells"].values()) >= 3
    assert not any(c["status"] == "missing" for c in cells["cells"].values())


def test_every_maldives_section_says_which_amendments_it_lacks(corpus):
    secs = [s for s in corpus.sections if s.act_key == "MV-EA-2008"]
    assert len(secs) == 29
    for s in secs:
        assert s.status == "amended" and "Eighth" in s.amendment_notes[0] and "Ninth" in s.amendment_notes[0]
        assert "Labour Relations Authority 1" not in s.text and "Unofficial Translation" not in s.text  # no page header left inside
        assert gate_currency(s).status == "warn"
    assert "termination procedures" in corpus.get("MV-EA-2008-s22").amendment_notes[0]
    assert corpus.get("MV-EA-2008-s65") is None  # quotas and permits: the Eighth Amendment's subject


async def test_the_sample_is_checked_on_maldivian_law(docs):
    from ain.orchestrator import new_job, run_pipeline

    data = (docs / "migrant_mv_contract.txt").read_bytes()
    doc, facts, _ = build_document(data, "migrant_mv_contract.txt")
    assert (facts.destination_country, facts.salary_currency, facts.hours_per_week, facts.passport_held_by) == ("Maldives", "MVR", 60, "employer")
    assert "mv_employment" in decide(facts, doc.text.lower()).pack_ids
    r = await run_pipeline(new_job("mv"), data, "migrant_mv_contract.txt", None, "fake", confirm_timeout=0.1)
    rules = {k.rule_id for k in r.risks}
    assert {"PB-RECRUIT-FEE", "PB-DEDUCTION-CAP", "PB-NO-FORUM", "PB-PASSPORT"} <= rules and "PB-MIN-WAGE" not in rules
    cited = {v.claim.citation_id for v in r.ledger if v.verdict in ("verified", "partial")}
    assert {"MV-EA-2008-s70", "MV-EA-2008-s55", "MV-EA-2008-s66", "MV-EA-2008-s34-1", "MV-EA-2008-s13"} <= cited
    assert not any(c.startswith(("MY-", "SA-")) for c in cited)


def test_lettered_sub_sections_split_on_their_letters_and_keep_their_numbered_items(corpus):
    parts = bench.units(corpus.get("MV-EA-2008-s32").text)
    assert [p[:3] for p in parts[1:]] == ["(b)", "(c)", "(d)", "(e)", "(f)", "(g)"] and parts[0].startswith("32. (a)")
    wages = bench.units(corpus.get("MV-EA-2008-s55").text)
    assert len(wages) == 2 and "one third of the employee's wage" in wages[1] and wages[1].startswith("(b) An employer can make deductions")
