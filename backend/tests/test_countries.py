"""Destination countries: the registry, detection, routing, wage limits and the country-aware playbook."""

import dataclasses
import re
import unicodedata

import pytest

from ain import countries
from ain.agents import calculator
from ain.agents.ingestion import build_document, extract_facts, segment
from ain.agents.risk_analyst import load_rules
from ain.agents.router import PACK_LABELS, decide
from ain.models import Deduction, DocFacts, PackDecision, RouteDecision

# Registry figures (spec 33 step 0.2): each number, and the keys of a quote dict when a figure has several numbers
FIGURE_NUMBERS = {"min_wage": ("amount",), "deduction_cap": ("pct",), "hours_limit": ("day", "week")}
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
# a percentage that is a whole fraction may be written as that fraction ("half the wage", "one-fourth")
FRACTIONS = {2: ("half",), 3: ("one-third", "a third"), 4: ("one-fourth", "one-quarter", "a quarter", "quarter"),
             5: ("one-fifth",), 10: ("one-tenth",)}


def number_words(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{ONES[n // 100]} hundred" + (f" {number_words(n % 100)}" if n % 100 else "")
    return f"{number_words(n // 1000)} thousand" + (f" {number_words(n % 1000)}" if n % 1000 else "")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", t)).strip()


def states_number(quote: str, n: int, pct: bool = False) -> bool:
    """The quote writes n as digits (never inside a longer number), as words, or for a percentage as its fraction."""
    digits = re.sub(r"(?<=\d),(?=\d{3})", "", quote)
    if re.search(rf"(?<!\d){n}(?!\d)", digits):
        return True
    if pct and n == 33.33:  # a third is no whole percentage; the registry writes it to two places
        return any(re.search(rf"\b{f.replace('-', '[- ]')}\b", quote, re.I) for f in FRACTIONS[3])
    words = [number_words(n)] + (list(FRACTIONS.get(100 // n, ())) if pct and 100 % n == 0 else [])
    return any(re.search(r"\b" + re.escape(w).replace(r"\-", "[- ]").replace(r"\ ", "[- ]") + r"\b", quote, re.I) for w in words)


def figure_problems(c: countries.Country, corpus) -> list[str]:
    """Why a registry figure is not stated, verbatim, by the section it cites (empty when every figure is). A domestic
    block's own figures (spec 33 step 1.2) are checked against its own pack, and its Labor Law exclusion quote too."""
    out = []
    d = c.domestic or {}
    regimes = [("", c.pack, {n: getattr(c, n) for n in FIGURE_NUMBERS})]
    if d:
        regimes.append(("domestic.", d["pack"], {n: d.get(n) for n in FIGURE_NUMBERS}))
        ex, sec = d["exclusion"], corpus.get(d["exclusion"]["citation_id"])
        if sec is None or c.pack not in sec.packs or _norm(ex["quote"]) not in _norm(sec.text):
            out.append(f"{c.code} domestic.exclusion: quote is not verbatim in {ex['citation_id']}")
    for prefix, pack, figures in regimes:
        out += _figure_problems(c.code, pack, figures, corpus, prefix)
    return out


def _figure_problems(code: str, pack: str, figures: dict, corpus, prefix: str) -> list[str]:
    out = []
    for name, keys in FIGURE_NUMBERS.items():
        fig = figures[name]
        if not fig:
            continue
        name = prefix + name
        keys = [k for k in keys if fig.get(k) is not None]  # a limit the law does not set (the Regulation has no weekly hours)
        sec = corpus.get(fig["citation_id"])
        if sec is None or pack not in sec.packs:
            out.append(f"{code} {name}: {fig['citation_id']} is not {code} law in the corpus")
            continue
        for key in keys:
            quote = fig.get("quote")
            quote = quote.get(key) if isinstance(quote, dict) else quote if len(keys) == 1 else None
            if not quote:
                out.append(f"{code} {name}.{key}: no quote")
            elif _norm(quote) not in _norm(sec.text):
                out.append(f"{code} {name}.{key}: quote is not verbatim in {fig['citation_id']}")
            elif not states_number(_norm(quote), fig[key], pct=key == "pct"):
                out.append(f"{code} {name}.{key}: the quote does not state {fig[key]}")
        for kind in fig.get("covers") or []:  # a cap limited to the kinds of deduction its section lists
            if _norm(kind["quote"]) not in _norm(sec.text):
                out.append(f"{code} {name}.covers {kind['what']['en']}: quote is not verbatim in {fig['citation_id']}")
    return out


def _route(*packs):
    return RouteDecision(packs=[PackDecision(pack=p, label=p, reason="t") for p in packs])


def test_registry_covers_the_main_destinations():
    codes = {c.code for c in countries.load_countries()}
    assert {"SA", "AE", "MY", "QA", "OM", "KW", "SG", "BH", "MV"} <= codes
    packs = [c.pack for c in countries.load_countries()]
    assert len(packs) == len(set(packs))
    assert all(p in PACK_LABELS for p in packs)


def test_registry_figures_are_stated_in_the_cited_sections(corpus):
    for c in countries.load_countries():
        assert figure_problems(c, corpus) == [], c.code
    figures = [n for c in countries.load_countries() for n in FIGURE_NUMBERS if getattr(c, n)]
    assert len(figures) >= 9  # 7 deduction caps, Malaysia's minimum wage and hours on main at spec 33 step 0.2


def _country(code):
    return next(c for c in countries.load_countries() if c.code == code)


@pytest.mark.parametrize(
    "code, change, problem",
    [
        # a wrong quote
        ("SA", lambda c: {"deduction_cap": {**c.deduction_cap, "quote": c.deduction_cap["quote"].replace("half", "most")}}, "not verbatim"),
        ("MY", lambda c: {"min_wage": {**c.min_wage, "citation_id": "MY-EA-1955-s24"}}, "not verbatim"),
        ("QA", lambda c: {"deduction_cap": {k: v for k, v in c.deduction_cap.items() if k != "quote"}}, "no quote"),
        ("SA", lambda c: {"deduction_cap": {**c.deduction_cap, "citation_id": "MY-EA-1955-s24"}}, "is not SA law"),
        # a wrong figure
        ("SA", lambda c: {"deduction_cap": {**c.deduction_cap, "pct": 25}}, "does not state 25"),
        ("KW", lambda c: {"deduction_cap": {**c.deduction_cap, "pct": 50}}, "does not state 50"),
        ("MY", lambda c: {"min_wage": {**c.min_wage, "amount": 1800}}, "does not state 1800"),
        ("MV", lambda c: {"deduction_cap": {**c.deduction_cap, "covers": [{"what": {"en": "fees"}, "quote": "recruitment fees"}]}}, "covers fees: quote is not verbatim"),
        ("MY", lambda c: {"hours_limit": {**c.hours_limit, "day": 10}}, "hours_limit.day: the quote does not state 10"),
        ("MY", lambda c: {"hours_limit": {**c.hours_limit, "quote": c.hours_limit["quote"]["day"]}}, "hours_limit.day: no quote"),
    ],
)
def test_a_wrong_quote_or_figure_fails(corpus, code, change, problem):
    c = _country(code)
    problems = figure_problems(dataclasses.replace(c, **change(c)), corpus)
    assert any(problem in p for p in problems), problems


def test_numbers_are_read_as_digits_words_or_fractions():
    assert [number_words(n) for n in (8, 45, 50, 1700)] == ["eight", "forty-five", "fifty", "one thousand seven hundred"]
    assert states_number("Monthly: RM1,700", 1700) and states_number("not exceed (50%) fifty percent", 50)
    assert states_number("more than forty five hours", 45)
    assert states_number("may not exceed half the wage", 50, pct=True) and states_number("within the limits of one-fourth", 25, pct=True)
    assert not states_number("a fee of 150 riyals", 50) and not states_number("RM 1,7000", 1700)
    assert not states_number("half the wage", 50)  # a fraction counts only for a percentage
    assert not states_number("three quarters of his wage", 25, pct=True)
    assert states_number("or one third of the employee's wage", 33.33, pct=True) and not states_number("half the wage", 33.33, pct=True)


def test_registry_has_room_for_domestic_and_end_of_service_blocks():
    # spec 33 step 3.3: only Saudi Arabia's formula is quoted step by step (tests/test_end_of_service.py checks it)
    assert [c.code for c in countries.load_countries() if c.end_of_service] == ["SA"]
    # spec 33 step 1.2: only Saudi Arabia has a domestic block so far, and its pack is a router label
    assert [c.code for c in countries.load_countries() if c.domestic] == ["SA"]
    sa = _country("SA")
    assert sa.domestic["general_law"] == "excluded" and sa.domestic["pack"] in PACK_LABELS


@pytest.mark.parametrize(
    "change, problem",
    [
        (lambda d: {"exclusion": {**d["exclusion"], "quote": "Domestic workers are covered"}}, "domestic.exclusion"),
        (lambda d: {"deduction_cap": {**d["deduction_cap"], "pct": 50}}, "domestic.deduction_cap.pct: the quote does not state 50"),
        (lambda d: {"hours_limit": {**d["hours_limit"], "citation_id": "SA-LABOR-2005-a98"}}, "domestic.hours_limit: SA-LABOR-2005-a98 is not SA law"),
    ],
)
def test_a_wrong_domestic_quote_or_figure_fails(corpus, change, problem):
    sa = _country("SA")
    problems = figure_problems(dataclasses.replace(sa, domestic={**sa.domestic, **change(sa.domestic)}), corpus)
    assert any(problem in p for p in problems), problems


def test_every_country_has_its_own_law_in_the_playbook(corpus):
    rules = load_rules()
    for c in countries.load_countries():
        anchors = [a for r in rules for a in r.pack_anchors.get(c.pack, [])]
        assert len(anchors) >= 2, f"{c.code} has too little host-country law"
        for a in anchors:
            assert c.pack in corpus.get(a["citation_id"]).packs, f"{a['citation_id']} is not {c.code} law"
    known = {p for c in countries.load_countries() for p in countries.packs_of(c)}  # domestic packs too (spec 33 step 1.2)
    for r in rules:
        assert set(r.pack_anchors) <= known | {"std_recruitment"}, r.id


@pytest.mark.parametrize(
    "text, code",
    [
        ("The worker will be employed at a site in Riyadh.", "SA"),
        ("Place of work: Dubai, U.A.E.", "AE"),
        ("কর্মস্থল: সৌদি আরবে একটি নির্মাণ প্রতিষ্ঠান", "SA"),
        ("কর্মী মালয়েশিয়ায় কাজ করবেন", "MY"),
        ("Employer: Gulf Star W.L.L., Manama", "BH"),
    ],
)
def test_detects_destination_in_english_and_bangla(text, code):
    assert countries.detect(text).code == code


def test_aliases_match_whole_words_only():
    assert countries.detect("A woman worker shall receive maternity leave.") is None  # not "Oman"
    assert countries.detect("Salary paid in Singapore; recruitment through Dhaka; one visit to Doha, Doha.").code == "QA"  # most mentions wins


def test_router_adds_each_country_pack_and_nothing_for_unknown_destinations():
    for c in countries.load_countries():
        for name in (c.name["en"], c.code, c.aliases[0]):
            route = decide(DocFacts(doc_type="employment", destination_country=name), "recruiting agency")
            assert c.pack in route.pack_ids, name
            assert "bd_labour" not in route.pack_ids
    route = decide(DocFacts(doc_type="employment", destination_country="Italy"), "recruiting agency")
    assert route.pack_ids == {"bd_contract", "bd_migration", "ilo", "std_recruitment", "ilo_supervisory"}


def test_money_in_any_destination_currency():
    for text, amount, cur in [
        ("2. Salary. A basic salary of SAR 1,500 per month.", 1500, "SAR"),
        ("2. Salary. The monthly wage is 1,250 riyals.", 1250, "SAR"),
        ("2. Salary. Basic wage KWD 120 per month.", 120, "KWD"),
        ("2. Salary. Basic salary S$ 650 per month.", 650, "SGD"),
    ]:
        f = extract_facts(text, segment(text))
        assert (f.salary_amount, f.salary_currency) == (amount, cur), text
    f = extract_facts("2. Salary. Fill in form 3 and the salary of AED 1,800.", segment("2. Salary. Fill in form 3 and the salary of AED 1,800."))
    assert (f.salary_amount, f.salary_currency) == (1800, "AED")  # "rm 3" inside "form 3" is not money


def test_calculator_applies_each_countrys_cap():
    deductions = [Deduction(label="fees", amount=400), Deduction(label="room", amount=150)]
    w = calculator.compute(DocFacts(salary_amount=1000, salary_currency="SAR", deductions=deductions), _route("sa_labour"))
    assert w.over_cap and w.deduction_cap_pct == 50 and w.cap_citation == "SA-LABOR-2005-a93"
    assert w.minimum_wage is None and not w.below_minimum  # no Saudi minimum wage in the corpus
    w = calculator.compute(DocFacts(salary_amount=200, salary_currency="KWD", deductions=[Deduction(label="room", amount=60)]), _route("kw_labour"))
    assert w.over_cap and w.deduction_cap_pct == 25  # Kuwait allows only a quarter
    w = calculator.compute(DocFacts(salary_amount=300, salary_currency="BHD", deductions=[Deduction(label="room", amount=200)]), _route("bh_labour"))
    assert w.deduction_cap_pct is None and not w.over_cap  # Bahrain has no overall cap we can cite


def test_saudi_contract_routes_saudi_law(docs):
    doc, facts, _ = build_document((docs / "migrant_sa_contract.txt").read_bytes(), "migrant_sa_contract.txt")
    assert facts.destination_country == "Saudi Arabia" and facts.salary_currency == "SAR"
    assert sum(d.amount for d in facts.deductions) == 650
    route = decide(facts, doc.text.lower())
    assert {"bd_migration", "ilo", "sa_labour"} <= route.pack_ids


async def test_saudi_contract_risks_cite_saudi_law(docs):
    from ain.orchestrator import new_job, run_pipeline

    data = (docs / "migrant_sa_contract.txt").read_bytes()
    r = await run_pipeline(new_job("sa"), data, "migrant_sa_contract.txt", None, "fake", confirm_timeout=0.1)
    found = {k.rule_id for k in r.risks}
    assert {"PB-PASSPORT", "PB-RECRUIT-FEE", "PB-DEDUCTION-CAP", "PB-RETURN-TICKET", "PB-END-OF-SERVICE", "PB-CLAIM-WAIVER"} <= found
    cited = {v.claim.citation_id for v in r.ledger if v.verdict != "dropped"}
    assert {"SA-LABOR-2005-a40", "SA-LABOR-2005-a84", "SA-LABOR-2005-a93"} <= cited
    cap = next(k for k in r.risks if k.rule_id == "PB-DEDUCTION-CAP")
    assert "50%" in cap.title.en and "৫০%" in cap.title.bn
    ticket = next(k for k in r.risks if k.rule_id == "PB-RETURN-TICKET")
    assert "Saudi Arabia's" in ticket.citizen_line.en and "সৌদি আরবের" in ticket.citizen_line.bn
    assert not re.search(r"\{\w+\}", ticket.mitigation_clause)  # every placeholder was filled


async def test_recruitment_standards_back_the_law_but_are_marked_as_not_law(docs, corpus):
    from ain.agents.verifier import gate_currency
    from ain.orchestrator import new_job, run_pipeline

    standards = [s for s in corpus.sections if s.kind == "standard"]
    assert {s.act_key for s in standards} >= {"STD-ILO-FAIR-2019", "STD-EPP", "STD-RBA-2024"}
    assert all(s.packs == ["std_recruitment"] for s in standards)
    assert "voluntary standard, not law" in gate_currency(standards[0]).detail

    data = (docs / "migrant_sa_contract.txt").read_bytes()
    r = await run_pipeline(new_job("sa-std"), data, "migrant_sa_contract.txt", None, "fake", confirm_timeout=0.1)
    fee = next(k for k in r.risks if k.rule_id == "PB-RECRUIT-FEE")
    claims = [v for v in r.ledger if v.claim.risk_id == fee.id]
    order = [v.claim.citation_id for v in claims]
    assert order.index("SA-LABOR-2005-a40") < order.index("STD-EPP-LGRR")  # the law first, the standard after
    assert all(v.verdict == "verified" for v in claims if v.section and v.section.kind == "standard")
