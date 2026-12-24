"""Spec 38: what a contract nobody had tuned for showed on the live site. The wording is that contract's; the parties are made up."""

import pytest

from ain import countries, naming
from ain.agents import ablation, council, pay
from ain.agents.risk_analyst import _matching_clauses, load_rules
from ain.models import Clause
from ain.orchestrator import new_job, run_pipeline
from tests.conftest import RecordingLLM

OMAN = """EMPLOYMENT CONTRACT
This Contract is made between an example contracting company in Muscat, Sultanate of Oman (the Employer), through an example recruiting agency, Dhaka (the Agency), and the Worker.
1. Position and term. The Worker is employed as a Steel Fixer in Muscat, Oman for a period of two (2) years from the date of arrival.
2. Pay. The Employer shall pay the Worker the following amounts at the end of each month.
Basic salary: RO 90.000 per month
Food allowance: RO 15.000 per month
Overtime: RO 0.600 per hour
4. Deductions. Every month the Employer shall deduct from the Worker's salary (a) RO 20.000 for twelve (12) months, to recover the visa, medical test and recruitment expenses of RO 240.000; and (b) RO 8.000 for accommodation.
5. Passport. On arrival the Worker shall hand over his passport and resident card to the Employer's office, which shall keep them until the end of this Contract.
7. Travel. The Employer shall provide the air ticket from Dhaka to Muscat. The Worker shall pay for his own return ticket to Bangladesh at the end of this Contract.
8. Leaving early. If the Worker leaves the job before the end of the two years for any reason, he shall pay the Employer RO 300.000 as compensation.
9. Complaints. Any disagreement shall be decided by the Employer's manager alone. The Worker shall not complain to BMET, the Bangladesh Embassy, the labour office or any court.
"""


def fires(rule_id: str, text: str) -> bool:
    rule = next(r for r in load_rules() if r.id == rule_id)
    return bool(_matching_clauses(rule, [Clause(id="C1", index=0, text=text, start=0, end=len(text))]))


async def test_the_contract_from_the_live_test_keeps_all_six_of_its_problems():
    r = await run_pipeline(new_job("oman"), OMAN.encode(), "oman.txt", None, "fake", confirm_timeout=1)
    standing = {k.rule_id for k in r.risks if k.status != "dropped"}
    assert {"PB-PASSPORT", "PB-RECRUIT-FEE", "PB-RETURN-TICKET", "PB-CLAIM-WAIVER", "PB-EXIT-CHARGE", "PB-DEDUCTION-CAP"} <= standing
    assert (r.wage.promised, r.wage.net, r.wage.pct_deducted, r.wage.over_cap) == (90, 62, 31.1, True)
    assert [(d.amount, d.months) for d in r.facts.deductions] == [(20, 12), (8, None)]


@pytest.mark.parametrize("text", [
    "The Worker shall not complain to BMET, the Bangladesh Embassy, the labour office or any court.",
    "The Worker shall not\nfile any complaint against the Employer.",  # a PDF's line break
    "The employee cannot go to the labour court for any reason.",
    "The Worker agrees not to take legal action against the Company.",
    "The Worker is not allowed to contact BMET or the embassy.",
    "No complaint shall be made to any authority outside the Company.",
    "কর্মী BMET বা দূতাবাসে কোনো অভিযোগ করতে পারবে না।",
    "কর্মী কোনো অভিযোগ দায়ের করিতে পারিবে না।",
    "মালিকের বিরুদ্ধে মামলা করা যাবে না।",
])
def test_a_ban_on_complaints_is_seen_however_it_is_worded(text):
    assert fires("PB-CLAIM-WAIVER", text)


@pytest.mark.parametrize("text", [
    "The Worker may complain to BMET, the Embassy or any court at any time.",
    "Nothing in this Contract limits the Worker's right to complain to BMET or to sue.",
    "The Worker shall not take up other work without permission.",
    "The Employer shall not keep the passport in any case.",
    "কর্মী যেকোনো সময় BMET বা দূতাবাসে অভিযোগ করতে পারবেন।",
])
def test_a_right_to_complain_is_no_ban(text):
    assert not fires("PB-CLAIM-WAIVER", text) and not fires("PB-NO-FORUM", text)


@pytest.mark.parametrize(("text", "charge"), [
    ("If the Worker leaves the job before the end of the two years for any reason, he shall pay the Employer RO 300.000 as compensation.", True),
    ("The Worker shall pay SAR 3,000 to the Employer if he terminates this contract before the expiry of two years.", True),
    ("Should the employee break the contract, a penalty of AED 5,000 will be deducted from his final settlement.", True),
    ("The Worker who resigns forfeits his unpaid wages.", True),
    ("মেয়াদ শেষ হওয়ার আগে চাকরি ছাড়লে কর্মীকে RO 300 ক্ষতিপূরণ দিতে হবে।", True),
    ("The Worker shall pay for his own return ticket to Bangladesh at the end of this Contract.", False),
    ("When the Worker leaves the job at the end of the contract, the Employer shall pay the end-of-service gratuity.", False),
    ("The Worker may resign at any time without penalty.", False),
    ("If the Employer terminates the Contract, the Employer shall pay two months' wages as compensation.", False),
])
def test_money_for_leaving_is_told_from_money_due_to_the_worker(text, charge):
    assert fires("PB-EXIT-CHARGE", text) == charge


async def test_the_exit_charge_leaves_a_clause_to_the_recruitment_rule_and_out_of_the_adversarys_list(docs):
    """So the warmed samples' prompts stay as they were: in the Malaysian one the charge stands in the recruitment clause."""
    name, llm = "migrant_my_contract.txt", RecordingLLM()
    r = await run_pipeline(new_job(name), (docs / name).read_bytes(), name, None, "fake", confirm_timeout=1, llm=llm)
    assert "PB-EXIT-CHARGE" not in {k.rule_id for k in r.risks}
    assert "C8" in next(k for k in r.risks if k.rule_id == "PB-RECRUIT-FEE").clause_ids
    assert not any("PB-EXIT-CHARGE" in p["user"] + p["task"] for p in llm.payloads)


# ------------------------------------------------------------------ money with three decimals


@pytest.mark.parametrize(("place", "text", "want"), [
    ("Oman", "RO 20.000 for twelve (12) months, of RO 240.000; RO 0.600 per hour", "RO 20 for twelve (12) months, of RO 240; RO 0.600 per hour"),
    ("Oman", "RO 1,250.500 and 90.000 riyals. Basic salary (RO): 85.000.", "RO 1,250.50 and 90 riyals. Basic salary (RO): 85."),
    ("Kuwait", "KD 90.250, KD 8.275", "KD 90.25, KD 8.2750"),
    ("Bahrain", "১২০.০০০ দিনার", "১২০ দিনার"),
    ("Oman", "BDT 50.000 to the agency on 12.10.2026, clause 3.100.2", "BDT 50.000 to the agency on 12.10.2026, clause 3.100.2"),
    ("Malaysia", "RM 1.200 per month, OMR 20.000", "RM 1.200 per month, OMR 20"),
    (None, "RO 20.000 or 3.125 metres", "RO 20.000 or 3.125 metres"),
])
def test_rials_and_dinars_are_written_so_a_model_cannot_misread_them(place, text, want):
    assert pay.plain(text, countries.by_name(place)) == want


async def test_every_model_reads_twenty_rials_and_the_reader_sees_the_contracts_own_figures(corpus):
    policy = b"1. Deductions. The company deducts no more than RO 10.000 per month from wages. Every worker keeps his own passport at all times."
    llm = RecordingLLM()
    r = await run_pipeline(new_job("oman"), OMAN.encode(), "oman.txt", None, "fake", confirm_timeout=1, llm=llm, policy=(policy, "policy.txt"))
    await ablation.run(llm, corpus, r)
    await council.chat(llm, r, "Is this charge legal?", [council.PERSONAS[0].id], None, [])
    sent = [p["user"] for p in llm.payloads]
    assert {"facts", "adversary_hypotheses", "policy_check", "ablation_plain"} <= {p["task"] for p in llm.payloads}
    assert any("RO 20 for twelve" in t for t in sent) and any("RO 10 per month" in t for t in sent)
    assert not [t for t in sent if "20.000" in t or "300.000" in t or "10.000" in t]
    assert "RO 20.000" in r.document.text and any("RO 300.000" in c.text for c in r.document.clauses)


def test_our_own_figures_keep_their_fraction():
    assert [naming.amount(n) for n in (1200, 62.0, 90.5, 10.25, 8.275, 0.1 + 0.2)] == ["1,200", "62", "90.50", "10.25", "8.275", "0.30"]
