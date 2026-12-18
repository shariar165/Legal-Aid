"""Spec 33 step 3.3: the end-of-service line on the money strip, from the registry's quoted formula."""

import asyncio
import re
import unicodedata

import pytest

from ain import config, countries
from ain.agents import ledger as ledger_mod
from ain.models import Promises
from ain.orchestrator import new_job, run_pipeline

SA_STEPS = None


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", t)).strip()


def _sa():
    return next(c for c in countries.load_countries() if c.code == "SA")


def test_every_end_of_service_quote_is_verbatim_in_the_cited_article(corpus):
    found = 0
    for c in countries.load_countries():
        eos = c.end_of_service
        if not eos:
            continue
        found += 1
        sec = corpus.get(eos["citation_id"])
        assert sec is not None and c.pack in sec.packs, c.code
        text = _norm(sec.text)
        quotes = [eos["when"]["quote"], eos["basis"]["quote"], *(s["quote"] for s in eos["steps"])]
        if eos.get("pro_rata"):
            quotes.append(eos["pro_rata"]["quote"])
        for q in quotes:
            assert _norm(q) in text, (c.code, q)
    assert found >= 1


def test_the_saudi_steps_state_their_own_numbers():
    first, later = _sa().end_of_service["steps"]
    assert (first["from_year"], first["to_year"], first["months_per_year"]) == (1, 5, 0.5)
    assert "half a month" in first["quote"] and "first five years" in first["quote"]
    assert (later["from_year"], later["to_year"], later["months_per_year"]) == (6, None, 1)
    assert "one month" in later["quote"] and "subsequent" in later["quote"]


@pytest.mark.parametrize("months, award", [(12, 0.5), (24, 1.0), (30, 1.25), (60, 2.5), (72, 3.5), (84, 4.5), (0, 0.0)])
def test_the_saudi_formula_with_pro_rata_years(months, award):
    assert ledger_mod.end_of_service_months(_sa().end_of_service, months) == award


def test_without_a_pro_rata_quote_only_whole_years_count():
    eos = {k: v for k, v in _sa().end_of_service.items() if k != "pro_rata"}
    assert ledger_mod.end_of_service_months(eos, 30) == 1.0


def _run(sample="migrant_sa"):
    from ain import api

    s = next(x for x in api.SAMPLES if x["id"] == sample)
    data = (config.DEMO_DIR / "docs" / s["file"]).read_bytes()
    told = Promises.model_validate_json((config.DEMO_DIR / "promises" / s["promises_file"]).read_text(encoding="utf-8")) if "promises_file" in s else None
    return asyncio.run(run_pipeline(new_job(s["file"]), data, s["file"], "sample", "fake", confirm_timeout=1, promises=told))


@pytest.fixture
def ledger_on(monkeypatch):
    monkeypatch.setattr(config, "ledger_enabled", lambda: True)


def _eos_lines(r):
    return [l for l in r.four_ledgers.claim_projection.lines if l.citation_id == "SA-LABOR-2005-a84"]


def test_the_saudi_sample_shows_the_line_with_its_arithmetic(ledger_on):
    r = _run()
    [line] = _eos_lines(r)
    months = r.four_ledgers.claim_projection.term.months
    assert line.amount == ledger_mod.end_of_service_months(_sa().end_of_service, months) * r.facts.salary_amount
    assert "½ month × 2 years" in line.label.en and "SAR 1,000" in line.label.en
    assert "আধা মাস × ২ বছর" in line.label.bn
    assert line.basis == "projected" and line.risk_id == next(k.id for k in r.risks if k.rule_id == "PB-END-OF-SERVICE")


def test_a_dropped_claim_shows_no_line(ledger_on):
    r = _run()
    risk = next(k for k in r.risks if k.rule_id == "PB-END-OF-SERVICE")
    for v in r.ledger:
        if v.claim.risk_id == risk.id:
            v.verdict = "dropped"
    cp = ledger_mod.claim_projection(r.facts, r.wage, r.risks, r.ledger, None)
    assert not [l for l in cp.lines if l.citation_id == "SA-LABOR-2005-a84"]


def test_no_term_or_no_wage_shows_no_line(ledger_on):
    r = _run()
    no_term = r.facts.model_copy(update={"contract_months": None})
    assert ledger_mod._end_of_service_line(no_term, r.risks, r.ledger, None, "") is None
    no_wage = r.facts.model_copy(update={"salary_amount": None})
    assert ledger_mod._end_of_service_line(no_wage, r.risks, r.ledger, 24, "") is None


def test_a_country_without_a_quoted_formula_gets_no_line(ledger_on):
    r = _run("migrant_text")  # Malaysia: no end-of-service formula in the registry
    assert not [l for l in r.four_ledgers.claim_projection.lines if "End-of-service" in l.label.en]


@pytest.mark.parametrize("sample", ["migrant_sa_domestic", "migrant_mv"])
def test_samples_outside_art_84_get_no_line(ledger_on, sample):
    """A housemaid is outside the Labor Law (Art. 7), and the Maldives has no quoted formula: no Art. 84 line."""
    r = _run(sample)
    assert not _eos_lines(r)
