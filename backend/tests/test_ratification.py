"""Who is bound by an international instrument (spec 29 step 2.1)."""

import io
from datetime import date

import pytest
from docx import Document as Docx

from ain import countries, ratification
from ain.export import memo_docx
from ain.orchestrator import new_job, run_pipeline

MY = "migrant_my_contract.txt"


def test_every_ilo_convention_in_the_corpus_has_a_row_for_bangladesh_and_every_destination(corpus):
    codes = ["BD"] + [c.code for c in countries.load_countries()]
    instruments = {ratification.instrument(s.act_key) for s in corpus.sections if s.kind == "law"} - {None}
    assert {"C029", "C095", "C181", "P029", "ICRMW"} <= instruments
    for inst in instruments:
        rows = ratification.table()[inst]
        assert rows["url"].startswith(("https://normlex.ilo.org/", "https://treaties.un.org/")) and rows["checked"]
        for code in codes:
            row = rows["countries"][code]
            assert isinstance(row["ratified"], bool)
            assert bool(row.get("date")) == row["ratified"], f"{inst} {code}: a ratification has a date, a non-ratification none"


def test_a_ratified_and_an_unratified_instrument():
    c029 = ratification.status("ILO-C029", ["BD", "MY"])
    assert not c029.persuasive and c029.note.en == "Ratified by Bangladesh and Malaysia."
    c181 = ratification.status("ILO-C181", ["BD", "MY"])
    assert c181.persuasive and [p.ratified for p in c181.parties] == [False, False]
    assert "not ratified by bangladesh or malaysia" in c181.note.en.lower() and "persuasive" in c181.note.en
    c095 = ratification.status("ILO-C095", ["BD", "MY"])
    assert c095.note.en == "Ratified by Malaysia; not by Bangladesh." and not c095.persuasive


def test_the_protocol_and_the_un_convention_bind_bangladesh():
    # spec 29 step 2.4: the binding anchors for recruitment fees and passports
    for key in ("ILO-P029", "UN-ICRMW-1990"):
        r = ratification.status(key, ["BD", "MY"])
        assert r.parties[0].ratified and not r.persuasive
    assert ratification.status("UN-ICRMW-1990", ["BD", "MY"]).note.en == "Ratified by Bangladesh; not by Malaysia."


def test_ratified_but_not_yet_in_force_is_not_binding_yet():
    before, after = date(2026, 11, 29), date(2027, 1, 15)
    ae = ratification.status("ILO-P029", ["AE"], today=before)
    assert ae.persuasive and not ae.parties[0].ratified and ae.parties[0].in_force == "15 Jan 2027"
    assert "ratified it on 15 Jan 2026; it is binding there only from 15 Jan 2027" in ae.note.en
    assert "Not ratified" not in ae.note.en  # it was ratified
    assert ratification.status("ILO-P029", ["BD", "AE"], today=after).note.en == "Ratified by Bangladesh and United Arab Emirates."


async def test_no_risk_rests_only_on_an_instrument_neither_party_ratified(docs, corpus):
    """spec 29 step 2.4, "Done when": a risk resting on law has national law or a binding instrument behind it."""
    for name in ("migrant_my_contract.txt", "migrant_sa_contract.txt", "rmg_dhaka_epz.txt"):
        r = await run_pipeline(new_job(name), (docs / name).read_bytes(), name, "sample", "fake")
        for risk in r.risks:
            laws = [v.claim.citation_id for v in r.ledger if v.claim.risk_id == risk.id and v.verdict in ("verified", "partial")
                    and corpus.get(v.claim.citation_id).kind == "law"]
            binding = [c for c in laws if c not in r.ratification or not r.ratification[c].persuasive]
            assert binding or not laws, f"{name} {risk.id}: rests only on {laws}"


def test_national_law_and_supervisory_comments_have_no_ratification():
    assert ratification.status("BD-LABOUR-2006", ["BD"]) is None
    assert ratification.status("ILO-CEACR-C029-2021", ["BD"]) is None


@pytest.mark.parametrize(("code", "parties"), [(None, ["BD"]), ("MY", ["BD", "MY"]), ("BD", ["BD"])])
def test_parties(code, parties):
    assert ratification.parties(code) == parties


async def test_c181_reads_not_ratified_in_the_checks_the_result_and_the_docx(docs):
    r = await run_pipeline(new_job(MY), (docs / MY).read_bytes(), MY, "sample", "fake")
    assert r.route.parties == ["BD", "MY"]
    v = next(v for v in r.ledger if v.claim.citation_id == "ILO-C181-a7")
    g1 = next(g for g in v.gates if g.gate == "existence")
    assert g1.status == "pass" and "Not ratified by Bangladesh or Malaysia" in g1.detail
    assert v.verdict == "verified"  # informs, decides nothing
    assert r.ratification["ILO-C181-a7"].persuasive
    assert "ILO-C181-a7" in r.model_dump()["ratification"]  # sent to the UI
    assert not any(cid.startswith(("BD-", "MY-")) for cid in r.ratification)
    doc = Docx(io.BytesIO(memo_docx(r)))
    text = " ".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for row in t.rows for c in row.cells])
    assert "Not ratified by Bangladesh or Malaysia" in text


async def test_the_docx_reads_like_a_lawyers_memo(docs):
    """spec 29 step 5.6: header, a risk table before the analysis, ratification marks, page numbers, fixed ledger widths."""
    from docx.oxml.ns import qn

    r = await run_pipeline(new_job(MY), (docs / MY).read_bytes(), MY, "sample", "fake")
    d = Docx(io.BytesIO(memo_docx(r)))
    head, glance, ledger = d.tables[0], d.tables[1], d.tables[-1]
    assert [row.cells[0].text for row in head.rows] == ["To", "From", "Date", "Re"]
    assert not head.rows[3].cells[1].text.endswith(".txt")  # the document's title, not its file name
    assert [c.text for c in glance.rows[0].cells] == ["#", "Risk", "Severity", "Law", "Fix"]
    live = [k for k in r.risks if k.status != "dropped"]
    assert len(glance.rows) == len(live) + 1
    body = [p.text for p in d.paragraphs]
    assert body.index("Risks at a glance") < body.index("Executive summary")  # page 1, before the analysis
    assert any("(BD ✓ · MY ✓)" in row.cells[3].text or "✗" in row.cells[3].text for row in glance.rows[1:])
    widths = [int(c.get(qn("w:w"))) for c in ledger._tbl.tblGrid.findall(qn("w:gridCol"))]
    assert len(widths) == 5 and min(widths) / sum(widths) >= 0.149
    footer = d.sections[0].footer._element.xml
    assert "PAGE" in footer and "NUMPAGES" in footer
