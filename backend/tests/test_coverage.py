"""Coverage report (spec 33 step 0.1): the gaps table, the count, and the public endpoint."""

import datetime as dt
import re
from collections import Counter

import yaml

from ain import countries, coverage
from ain.agents.risk_analyst import load_rules


def test_coverage_gaps_are_sourced_and_name_real_cells():
    codes = {c.code for c in countries.load_countries()}
    rules = {r.id for r in load_rules()}
    rows = coverage.load_gaps()
    assert rows, "the seed row (SA · PB-MIN-WAGE) is gone"
    for g in rows:
        assert set(g) == {"country", "rule", "reason", "source", "checked"}, g
        assert g["country"] in codes and g["rule"] in rules, g
        assert re.match(r"https?://\S+$", g["source"]), g
        assert isinstance(g["checked"], dt.date), g  # YAML reads an ISO date as a date
        assert g["reason"].strip(), g
    assert len({(g["country"], g["rule"]) for g in rows}) == len(rows)


def test_a_sourced_absence_never_sits_on_an_anchored_cell():
    by_code = {c.code: c for c in countries.load_countries()}
    rules = {r.id: r for r in load_rules()}
    for g in coverage.load_gaps():
        assert not rules[g["rule"]].pack_anchors.get(by_code[g["country"]].pack), f"{g['country']} · {g['rule']} has an anchor"


def test_the_report_adds_up(corpus):
    from ain.api import SAMPLES

    rep = coverage.report()
    t = rep["totals"]
    registry = countries.load_countries()
    rules = coverage.country_rules()
    assert t["cells"] == len(rules) * len(registry) == t["cells_ok"] + t["cells_na"] + t["cells_missing"]
    packs = {p for c in registry for p in countries.packs_of(c)}  # a domestic-worker pack counts for its country
    assert t["destination_sections"] == sum(1 for s in corpus.sections if set(s.packs) & packs)
    assert sum(d["sections"] for d in rep["destinations"]) == t["destination_sections"]  # one country per section
    assert t["sections"] == len(corpus.sections) == t["bangladesh_sections"] + t["destination_sections"] + t["other_sections"]
    assert t["samples"] == len(SAMPLES)
    assert t["gold_docs"] == len(yaml.safe_load(coverage.GOLD_FILE.read_text(encoding="utf-8")))
    # every sample and gold doc lands in exactly one place
    placed = [s for d in rep["destinations"] for s in d["samples"]] + rep["bangladesh"]["samples"]
    assert sorted(placed) == sorted(s["id"] for s in SAMPLES)
    assert len([g for d in rep["destinations"] for g in d["gold"]] + rep["bangladesh"]["gold"]) == t["gold_docs"]


def test_cells_read_anchors_and_gaps():
    cells = {d["code"]: d["cells"] for d in coverage.report()["destinations"]}
    sa = cells["SA"]["PB-MIN-WAGE"]
    assert sa["status"] == "n/a" and sa["source"].startswith("https://www.ilo.org/") and sa["checked"] == "2026-12-03"
    assert cells["MY"]["PB-MIN-WAGE"] == {"status": "ok", "anchors": ["MY-MWO-2024-p3"]}
    assert cells["MY"]["PB-HOURS"]["flag"] == "ledger.enabled"  # anchored, but in a prompt only with the flag on
    assert cells["KW"]["PB-RECRUIT-FEE"]["status"] == "missing"


def test_demo_documents_are_placed_by_the_country_they_name():
    rep = coverage.report()
    where = Counter(d["code"] for d in rep["destinations"] for _ in d["samples"])
    assert where == {"MY": 2, "SA": 3, "MV": 1}  # SA: the construction contract, with its policy, and the housemaid (spec 33 step 1.2)
    assert set(rep["bangladesh"]["samples"]) == {"rmg_epz", "control"}
    assert coverage.doc_country("migrant_my_contract_photo.jpg") == "MY"  # read from the cached OCR
    assert coverage.doc_country("long_migrant_msa.txt") == "SA"  # eval-only, still counted for Saudi Arabia


def test_coverage_endpoint_is_public_and_matches_the_report():
    from fastapi.testclient import TestClient

    from ain import api

    with TestClient(api.app) as client:
        resp = client.get("/api/coverage")  # no login, no cookie
    assert resp.status_code == 200
    body = resp.json()
    assert body["totals"] == coverage.report()["totals"]
    assert {d["code"] for d in body["destinations"]} == {c.code for c in countries.load_countries()}
    assert "job_id" not in resp.text and "user_id" not in resp.text


def test_markdown_has_the_matrix_and_every_destination():
    md = coverage.to_markdown(coverage.report())
    assert "| Rule | " + " | ".join(c.code for c in countries.load_countries()) + " |" in md
    for c in countries.load_countries():
        assert f"| {c.code} | {c.name['en']} |" in md
    assert "SA · PB-MIN-WAGE" in md
