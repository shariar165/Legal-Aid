"""Reading pay (spec 37): the salary is what the contract calls the salary, by the month, in the destination's own money."""

import pytest

from ain import countries
from ain.agents import calculator, drafter, pay
from ain.agents.ingestion import build_document, extract_facts, segment
from ain.agents.router import decide, refine_facts
from ain.models import DocFacts, L10n
from tests.conftest import RecordingLLM

PLACE = {"MY": "Selangor, Malaysia", "SA": "Riyadh, Saudi Arabia", "AE": "Dubai, United Arab Emirates", "QA": "Doha, Qatar", "OM": "Muscat, Oman",
         "KW": "Kuwait", "SG": "Singapore", "BH": "Manama, Bahrain", "MV": "Maldives"}


def contract(code: str, *clauses: str) -> str:
    return "\n".join([f"EMPLOYMENT CONTRACT\nPlace of work: {PLACE[code]}. Recruiting agency: Dhaka.", *clauses])


def read(text: str):
    facts = extract_facts(text, segment(text))
    return facts, calculator.compute(facts, decide(facts, text.lower()))


@pytest.mark.parametrize(
    ("clause", "amount"),
    [
        ("1. Salary. The basic salary is RM 1,200 per month. The Employer may deduct RM 300 per month for accommodation.", 1200),
        ("1. Overtime at RM 9.00 per hour over the normal salary.\n2. Wages: RM 1,700.00 per month", 1700),
        ("1. The Worker pays a service fee of RM 3,000 before wages start.\n2. Salary RM 1,700 monthly", 1700),
        ("1. The Worker shall pay RM 5,000 penalty if he leaves; no salary is due.\n2. Basic salary RM 1,200 per month.", 1200),
        ("1. A joining bonus of RM 300 is paid with the first salary of RM 1,700.", 1700),
        ("1. A basic salary, excluding overtime and allowances, of RM 1,700 per month.", 1700),
        ("1. Salary: not less than RM 1,700 per month.", 1700),
        ("1. The Worker shall be paid RM 1,500 per month. Salary is due on the 7th.", 1500),
        ("1. Remuneration\nThe Worker shall be paid a basic\nmonthly salary of RM\n1,000 payable at the end of each\nmonth.", 1000),  # a PDF's line breaks
        ("1. Basic Wage: RM 800\nHousing allowance: RM 300\nTotal: RM 1,100", 800),
        ("1. The Worker's pay is: (a) basic salary of RM 1,700 per month; (b) food allowance of RM 100 per month. No deduction shall be made.", 1700),
        ("1. If the Worker leaves, he pays RM 5,000 and loses unpaid wages.", None),
        ("1. The Worker loses unpaid wages and pays RM 5,000 to the Employer if he leaves.", None),
        ("1. The Worker shall pay the Employer RM 200 per month for lodging. Wages are paid on the 10th.", None),
    ],
)
def test_an_amount_is_the_salary_only_when_the_contract_calls_it_that(clause, amount):
    assert read(contract("MY", clause))[0].salary_amount == amount


@pytest.mark.parametrize(
    ("code", "clause", "amount", "currency"),
    [
        ("SA", "1. The basic salary is SR 1,000 per month.", 1000, "SAR"),
        ("SA", "1. The basic salary is 1000 S.R. per month.", 1000, "SAR"),
        ("SA", "1. A monthly wage of one thousand (1,000) Saudi Riyals.", 1000, "SAR"),
        ("SA", "১. মাসিক বেতন ১,০০০ রিয়াল।", 1000, "SAR"),
        ("QA", "1. The basic wage shall be 1,000 Riyals per month.", 1000, "QAR"),
        ("OM", "1. Basic salary RO 80.000 per month.", 80, "OMR"),
        ("KW", "1. Salary 75 dinars monthly.", 75, "KWD"),
        ("BH", "1. The basic salary is BD 120.000 per month.", 120, "BHD"),
        ("SG", "1. The basic salary is $800 per month.", 800, "SGD"),
        ("SG", "1. The basic salary is US$ 800 per month.", 800, "USD"),
        ("AE", "1. Salary: Dhs. 1,200/- per month", 1200, "AED"),
        ("MY", "১. বেতন মাসে ১২০০ রিঙ্গিত।", 1200, "RM"),
        ("MV", "1. Salary USD 250 per month.", 250, "USD"),
    ],
)
def test_money_is_read_the_way_the_destinations_contracts_write_it(code, clause, amount, currency):
    facts, _ = read(contract(code, clause))
    assert (facts.salary_amount, facts.salary_currency) == (amount, currency)


def test_taka_with_its_sign_and_with_the_amount_in_words():
    for clause in ("১। মাসিক বেতন ৳১২,৫০০।", "১। মূল বেতন: ১২,৫০০/- (বারো হাজার পাঁচশত) টাকা মাত্র।", "1. Your monthly gross salary will be BDT 12,500/= only."):
        facts, _ = read(f"নিয়োগপত্র, গাজীপুর\n{clause}")
        assert (facts.salary_amount, facts.salary_currency) == (12500, "BDT"), clause


def test_a_sign_counts_only_in_its_own_country():
    assert read(contract("MY", "1. Salary per Schedule, SR 120 of the table."))[0].salary_amount is None
    assert read(contract("SA", "1. Salary per Schedule, Sr. 12 of the table."))[0].salary_amount is None  # a serial number
    assert read(contract("MV", "1. Salary $250 per month."))[0].salary_currency == "USD"
    for c in countries.load_countries():
        assert not {s.lower() for s in c.currency_signs} & {a.lower() for a in c.currency_aliases}, c.code


@pytest.mark.parametrize("text", ["paid in RM, monthly", "salary in Taka, by bank", "wages: BDT , 25000 to be agreed", "salary RM. ", "SAR"])
def test_a_currency_with_no_figure_after_it_is_no_money_and_no_crash(text):
    read(contract("MY", f"1. {text}"))


@pytest.mark.parametrize(
    ("clause", "period"),
    [("1. The Worker is paid a wage of RM 8.72 per hour.", "hour"), ("1. The daily wage is RM 65.38.", "day"), ("1. Wages: RM 450 a week.", "week"),
     ("1. Annual salary: RM 14,400.", "year"), ("1. Wages: RM 65.38 per day (RM 1,700 per month).", None)],
)
def test_pay_by_the_hour_day_week_or_year_is_never_compared_with_a_monthly_minimum(clause, period):
    facts, wage = read(contract("MY", clause))
    assert facts.pay_period == period
    assert (wage is None and facts.salary_amount is None) if period else (wage.promised == 1700 and not wage.below_minimum)


def test_the_citizen_and_the_memo_say_when_the_pay_was_not_checked():
    view = drafter.citizen_view(decide(DocFacts(destination_country="Malaysia"), ""), [], [], None, L10n(bn="", en=""), [], pay_period="hour")
    [todo] = [c for c in view.cards if c.kind == "todo"]
    assert any("by the hour" in x.en and "ঘণ্টা" in x.bn for x in todo.lines)


async def test_the_memo_carries_the_caveat():
    memo, _ = await drafter.draft(RecordingLLM(), "doc", DocFacts(pay_period="day"), decide(DocFacts(), ""), [], [], None, lambda e: None)
    assert any("pay by the day" in c for c in memo.caveats)


@pytest.mark.parametrize(
    ("clause", "want"),
    [
        ("2. The Employer shall deduct RM 300 monthly for accommodation and RM 100 every month for food.", [("accommodation", 300), ("food", 100)]),
        ("2. The Employer may withhold RM 200 per month as security.", [("security", 200)]),
        ("2. Deductions.\n(a) recovery of costs of RM 3,000, at RM 250 per month for 12 months;\n(b) lodging of RM 200 per month.", [("recovery of costs", 250), ("lodging", 200)]),
        ("2. Wages and deductions.\n(a) basic salary RM 1,700 per month;\n(b) levy deducted RM 150 per month.", [("levy", 150)]),
        ("2. The Employer shall not deduct RM 50 per month or any other sum for lodging.", []),
        ("2. The Employer shall deduct from the Worker's monthly salary RM 3,000 for recruitment in 12 instalments.", []),  # a total, not a month's cut
        ("২. খাবার বাবদ মাসে ২০০ রিঙ্গিত কাটা হবে।", [("খাবার", 200)]),
        ("২. বেতন থেকে ২০০ রিঙ্গিত কাটা যাবে না।", []),
    ],
)
def test_monthly_deductions_in_a_list_and_in_running_text(clause, want):
    facts, _ = read(contract("MY", "1. Basic salary RM 1,700 per month.", clause))
    assert [(d.label, d.amount) for d in facts.deductions] == want


def test_a_salary_and_its_deductions_in_one_clause():
    """It used to read the salary itself as a deduction and find no salary at all."""
    facts, wage = read(contract("MY", "1. Pay. Basic wage of RM 1,200 per month, from which the Employer will deduct RM 700 per month for recruitment fees."))
    assert [(d.label, d.amount) for d in facts.deductions] == [("recruitment fees", 700)]
    assert (wage.promised, wage.net, wage.below_minimum, wage.over_cap) == (1200, 500, True, True)


def test_a_deduction_in_another_currency_is_not_subtracted():
    """"BDT 5,000 a month" used to be taken from RM 1,700 as RM 5,000: 294 % of the pay, and a take-home below zero."""
    facts, wage = read(contract("MY", "1. Salary. The basic salary is RM 1,700 per month.", "2. Deductions: RM 100 per month for the hostel and BDT 5,000 per month for the loan are deducted."))
    assert [(d.label, d.amount) for d in facts.deductions] == [("hostel", 100)] and wage.net == 1600


@pytest.mark.parametrize(
    ("answer", "text", "want"),
    [
        ({"salary_amount": 1200, "salary_currency": "MYR"}, "He gets 1200 every month in ringgit", (1200, "RM", None)),
        ({"salary_amount": 9, "salary_currency": "RM"}, "He gets 9 ringgit per hour", (None, "RM", "hour")),
        ({"salary_amount": True, "salary_currency": "RM"}, "x", (None, "RM", None)),
        ({"salary_amount": float("inf")}, "x", (None, None, None)),
    ],
)
async def test_the_routers_model_fills_the_salary_only_with_a_months_pay(answer, text, want):
    f = await refine_facts(RecordingLLM(overrides={"facts": answer}), DocFacts(destination_country="Malaysia"), text)
    assert (f.salary_amount, f.salary_currency, f.pay_period) == want


def test_the_demo_documents_read_as_before(docs):
    want = {"migrant_my_contract.txt": (1200, "RM", 650), "migrant_sa_contract.txt": (1000, "SAR", 650), "migrant_sa_domestic.txt": (1200, "SAR", 400),
            "migrant_mv_contract.txt": (6000, "MVR", 3100), "rmg_dhaka_epz.txt": (12500, "BDT", 0), "long_migrant_msa.txt": (1000, "SAR", 650)}
    for name, (amount, cur, cut) in want.items():
        _, f, _ = build_document((docs / name).read_bytes(), name)
        assert (f.salary_amount, f.salary_currency, sum(d.amount for d in f.deductions)) == (amount, cur, cut), name


def test_a_clause_full_of_figures_stays_quick():
    assert len(pay.money_in("RM 1," * 5000)) == pay.MAX_AMOUNTS


@pytest.mark.parametrize(
    ("clause", "want"),
    [
        ("2. The Employer shall deduct from the Worker's salary RM 300 per month for accommodation.", [("accommodation", 300, None)]),
        ("2. The Employer shall deduct from wages the sum of RM 300 each month for food.", [("food", 300, None)]),
        ("2. A sum of RM 300 will be deducted from the salary every month.", [("deduction", 300, None)]),
        ("2. Every month the Employer shall deduct from the Worker's salary RM 300 for accommodation and RM 100 for food.", [("accommodation", 300, None), ("food", 100, None)]),
        ("2. Each month the following are deducted: (i) accommodation RM 300; (ii) food RM 100.", [("accommodation", 300, None), ("food", 100, None)]),
        ("2. The Employer shall deduct from the monthly wages: hostel RM 200 per month; food RM 150 per month.", [("hostel", 200, None), ("food", 150, None)]),
        ("2. Every month the Employer shall deduct RM 200 from the salary for twelve (12) months, to recover the visa and medical expenses of RM 2,400.",
         [("visa and medical expenses", 200, 12)]),
        ("2. Deductions\nHostel: RM 200 per month\nFood: RM 150 per month\nTotal deductions: RM 350 per month", [("Hostel", 200, None), ("Food", 150, None)]),
        ("২. প্রতি মাসে কর্মীর বেতন থেকে থাকার খরচ বাবদ RM 300 কর্তন করা হবে।", [("থাকার খরচ", 300, None)]),
        ("২. বেতন থেকে প্রতি মাসে খাবার বাবদ ২০০ রিঙ্গিত ও বাসা বাবদ ১৫০ রিঙ্গিত কর্তন করা হবে।", [("খাবার", 200, None), ("বাসা", 150, None)]),
        # nothing is cut by the month here
        ("2. The Employer shall deduct RM 3,000 from the first salary for the visa.", []),
        ("2. Wages are paid by the 7th of each month and RM 500 may be deducted for damage.", []),
        ("2. The wages are paid every month and the Employer may deduct RM 500 for damage.", []),
        ("2. After deductions the Worker is left with RM 1,300 per month.", []),
    ],
)
def test_a_cut_is_monthly_when_the_contract_says_it_of_the_cutting(clause, want):
    facts, _ = read(contract("MY", "1. Basic salary RM 1,700 per month.", clause))
    assert [(d.label, d.amount, d.months) for d in facts.deductions] == want and facts.salary_amount == 1700


def test_the_whole_debt_is_not_a_months_cut():
    """"RM 100 every month for the levy of RM 1,200" used to take RM 1,300 a month from the pay."""
    facts, wage = read(contract("MY", "1. Basic salary RM 1,700 per month.", "2. The Employer shall deduct RM 100 every month for the levy of RM 1,200."))
    assert [(d.label, d.amount) for d in facts.deductions] == [("levy", 100)] and wage.net == 1600
