"""The corpus is the ground truth: every playbook anchor must resolve to real, verbatim statute text."""

import re
import unicodedata

from ain.agents.risk_analyst import load_rules


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", t)).strip()


def test_corpus_size_and_shape(corpus):
    assert len(corpus.sections) > 1000
    acts = {s.act_key for s in corpus.sections}
    for key in ("BD-CONTRACT-1872", "BD-LABOUR-2006", "BD-EPZLABOUR-2019", "BD-OEMA-2013", "BD-TRAFFICKING-2026", "ILO-C181", "MY-EA-1955", "EU-CSDDD-2024"):
        assert key in acts
    for s in corpus.sections:
        assert s.text.strip(), s.citation_id
        assert s.url.startswith("http"), s.citation_id
        assert s.packs, s.citation_id


def test_bdlaws_sections_link_to_official_pages(corpus):
    s27 = corpus.get("BD-CONTRACT-1872-s27")
    assert s27.url.startswith("http://bdlaws.minlaw.gov.bd/act-26/section-")
    assert "restrained from exercising a lawful profession" in s27.text


def test_every_playbook_anchor_exists_with_verbatim_quote(corpus):
    rules = load_rules()
    assert len(rules) >= 12
    checked = 0
    for rule in rules:
        groups = list(rule.anchors_by_pack.values()) + list(rule.pack_anchors.values())
        anchors = list(rule.anchors) + [a for group in groups for a in group]
        assert anchors, rule.id
        for a in anchors:
            sec = corpus.get(a["citation_id"])
            assert sec is not None, f"{rule.id}: {a['citation_id']} missing from corpus"
            assert _norm(a["quote"]) in _norm(sec.text), f"{rule.id}: quote not verbatim in {a['citation_id']}"
            checked += 1
    assert checked >= 20


def test_repealed_acts_point_to_a_successor_in_the_corpus(corpus):
    repealed = [s for s in corpus.sections if s.status == "repealed"]
    assert repealed, "the 2012 Trafficking Act should be present and marked repealed"
    for s in repealed:
        assert s.superseded_by and any(x.act_key == s.superseded_by for x in corpus.sections)


def test_labour_act_text_is_the_2026_amended_version(corpus):
    s46 = corpus.get("BD-LABOUR-2006-s46")
    assert "৬০ (ষাট) দিন" in s46.text  # 60 days before / after, inserted in 2026
    assert any("২০২৬" in n for n in s46.amendment_notes) or "[" in s46.text


def test_ilo_supervisory_observations_are_verbatim_and_marked_interpretive(corpus):
    from ain.agents.verifier import gate_currency
    from ain.naming import label

    sup = [s for s in corpus.sections if s.kind == "supervisory"]
    assert {s.citation_id for s in sup} >= {"ILO-CEACR-C087-2023-EPZ", "ILO-CEACR-C098-2023-EPZ", "ILO-CEACR-C029-2021-FL"}
    for s in sup:
        assert s.packs == ["ilo_supervisory"]
        assert "►Compilation" not in s.text and "https://" not in s.text  # page furniture of the source PDF is cut out
        assert "interpretive" in label(s).en
        g4 = gate_currency(s)
        assert g4.status == "pass" and "not binding" in g4.detail


def test_every_act_has_a_short_desk_label_whose_number_is_the_corpus_record(corpus):
    """Spec 29 step 3.1: the Case Desk's law cell. The act name is short; the section number is read from the record,
    and the Bangla form has Bangla digits."""
    from ain.naming import EN_TO_BN_DIGITS, SHORT_ACT, label, short_label

    keys = {s.act_key for s in corpus.sections if s.kind != "company_policy"}
    assert keys <= set(SHORT_ACT), f"no short name for {sorted(keys - set(SHORT_ACT))}"
    for s in corpus.sections:
        short, full = short_label(s), label(s)
        assert len(short.en) <= len(full.en) and len(short.bn) <= len(full.bn), short.en
        if s.kind == "law":  # same "· s.31" tail as the full label, which comes from the record
            assert short.en.split(" · ")[-1] == full.en.split(" · ")[-1]
            assert short.bn.split(" · ")[-1] == full.bn.split(" · ")[-1]
        if s.lang == "bn" or s.kind == "law":
            assert not any(c.isascii() and c.isdigit() for c in short.bn.split(" · ")[0]), short.bn
        if s.kind == "standard":
            assert "voluntary" in short.en and "স্বেচ্ছামূলক" in short.bn
        if s.kind == "supervisory":
            assert "interpretive" in short.en
    oema = corpus.get("BD-OEMA-2013-s31")
    assert short_label(oema).en == "OEMA 2013 · s.31"
    assert short_label(oema).bn == "অভিবাসী আইন ২০১৩ · ধারা " + "31".translate(EN_TO_BN_DIGITS)


def test_pinned_bm25_keeps_other_packs_exactly_still(corpus):
    """Spec 33 step 1.1: with the statistics pinned, a section added to one pack changes no other pack's ranking, not
    even a score's last digit, so another country's replay cache keys stay where they were."""
    from ain import retrieval
    from ain.models import Section

    base = [s for s in corpus.sections if s.act_key != "SA-LABOR-2005"]
    pin = retrieval.bm25_stats(base)
    new = Section(citation_id="ZZ-TEST-a1", jurisdiction="ZZ", act_key="ZZ-TEST", act="t", act_en="t", year=2026, section="1",
                  heading="Wages hours deduction passport", text="The employer shall pay wages and not deduct or keep the passport.",
                  lang="en", url="", act_url="", source="", retrieved_at="", packs=["zz"])
    before, after = retrieval.Corpus(base), retrieval.Corpus(base + [new])
    retrieval.pin_bm25(before._bm25, pin), retrieval.pin_bm25(after._bm25, pin)
    unpinned = retrieval.Corpus(base + [new])
    for q, packs in [("wage deduction passport", {"bd_labour"}), ("মজুরি কর্তন", {"bd_labour", "bd_epz"}), ("return ticket", {"ae_labour", "ilo"})]:
        old = [(s.citation_id, v) for s, v in before.search(q, packs, k=8)]
        assert [(s.citation_id, v) for s, v in after.search(q, packs, k=8)] == old, q
        tokens, n = retrieval.tokenize(q), len(base)
        assert list(after._bm25.get_scores(tokens)[:n]) == list(before._bm25.get_scores(tokens)[:n])  # every score, exactly
        assert list(unpinned._bm25.get_scores(tokens)[:n]) != list(before._bm25.get_scores(tokens)[:n])  # unpinned, they move
    assert "ZZ-TEST-a1" in [s.citation_id for s, _ in after.search("passport wages", {"zz"})]  # and the new pack is searchable
    assert retrieval.BM25_PIN.exists()


def test_the_saudi_labor_law_is_todays_text(corpus):
    """Spec 33 step 1.1: HRSD's current English text (with Royal Decree M/44), cited under the ids the 2005 text had."""
    from ain.agents.verifier import gate_currency
    from ain.naming import short_label

    sa = [s for s in corpus.sections if s.act_key == "SA-LABOR-2005"]
    assert len(sa) >= 25
    for cid in ("SA-LABOR-2005-a40", "SA-LABOR-2005-a61", "SA-LABOR-2005-a84", "SA-LABOR-2005-a93"):  # rules, gold, fixtures
        assert corpus.get(cid) is not None, cid
    for s in sa:
        assert s.status == "in_force" and s.source.startswith("https://www.hrsd.gov.sa/"), s.citation_id
        assert s.text.startswith(f"Article {s.section}:"), s.citation_id
        assert gate_currency(s).status == "pass", s.citation_id
    assert "M/44" in sa[0].amendment_notes[0]
    assert short_label(corpus.get("SA-LABOR-2005-a93")).en == "Saudi Labor Law (as amended 2025) · Art. 93"


def test_the_saudi_domestic_workers_regulation_is_a_pack_of_its_own(corpus):
    """Spec 33 step 1.2: HRSD's English PDF of the Regulation, cut article by article into pack sa_domestic."""
    from ain.agents.verifier import gate_currency
    from ain.naming import short_label

    dw = [s for s in corpus.sections if s.act_key == "SA-DOMESTIC-2024"]
    assert len(dw) >= 20
    for s in dw:
        assert s.packs == ["sa_domestic"] and s.status == "in_force", s.citation_id
        assert s.text.startswith(f"Article {s.section}:") and "Article" not in s.text[12:], s.citation_id  # one article each
        assert gate_currency(s).status == "pass", s.citation_id
    assert "does not state its decision number" in dw[0].amendment_notes[0]
    assert short_label(corpus.get("SA-DOMESTIC-2024-a20")).en == "Saudi Domestic Workers Regulation (2024) · Art. 20"
    assert short_label(corpus.get("SA-DOMESTIC-2024-a20")).bn == "সৌদি গৃহকর্মী প্রবিধান (২০২৪) · অনুচ্ছেদ ২০"


def test_the_pin_holds_every_token_of_the_packs_before_the_domestic_one(corpus):
    """Spec 33 step 1.2: the pin was appended (missing tokens only, at their value on main) before sa_domestic came in, so
    only the newest pack's own tokens score with fitted statistics; the statistics of every older pack cannot move."""
    import json

    from ain import retrieval

    pin = json.loads(retrieval.BM25_PIN.read_text(encoding="utf-8"))
    loose = {cid for s in corpus.sections for cid in [s.citation_id]
             if set(retrieval.tokenize(f"{s.heading} {s.heading} {s.text}")) - pin["idf"].keys()}
    assert loose and all(cid.startswith("SA-DOMESTIC-2024-") for cid in loose)
    assert pin["sections"] == 1163  # the 12-12 snapshot: an append changes no existing entry and no avgdl


def test_an_append_changes_no_pinned_entry():
    from ain import retrieval
    from ain.models import Section

    def sec(cid, text):
        return Section(citation_id=cid, jurisdiction="ZZ", act_key="ZZ", act="t", act_en="t", year=2026, section="1", heading="h",
                       text=text, lang="en", url="", act_url="", source="", retrieved_at="", packs=["zz"])

    pin = retrieval.bm25_stats([sec("a", "wages passport"), sec("b", "wages deduction")])
    old = dict(pin["idf"]), pin["avgdl"]
    n = retrieval.append_bm25_pin(pin, [sec("a", "wages passport"), sec("b", "wages deduction"), sec("c", "housemaid rest day")])
    assert n == 3 and {k: pin["idf"][k] for k in old[0]} == old[0] and pin["avgdl"] == old[1]


def test_a_citation_the_corpus_lacks_is_named_from_its_id(corpus):
    """Spec 35 (#54): the Case Room names an invented citation the way the corpus names a real one."""
    from ain.naming import id_label, short_label

    same = 0
    for s in corpus.sections:
        lab = id_label(s.citation_id)
        if lab and s.citation_id.lower().endswith(s.section.lower()):  # "47(5)" or "02(a)" are not in the id
            assert lab == short_label(s), s.citation_id
            same += 1
    assert same > 500
    invented = "BD-EPZLABOUR-2019-s999"
    assert corpus.get(invented) is None
    assert id_label(invented).en == "EPZ Labour Act 2019 · s.999"
    assert id_label("XX-MADE-UP-s4") is None and id_label("BD-LABOUR-2006-chapter9") is None


def test_csddd_says_it_binds_no_one_yet_and_only_very_large_companies(corpus):
    """spec 29 step 2.5: Art. 10 is cut from the consolidated text after Omnibus I (Directive (EU) 2026/470)."""
    from ain.agents.verifier import gate_currency

    sec = corpus.get("EU-CSDDD-2024-a10")
    assert sec.source.endswith("02024L1760-20260318") and "provide targeted and proportionate support to an SME" in sec.text
    g4 = gate_currency(sec)
    assert g4.status == "warn"
    for fact in ("2026/470", "26 July 2028", "26 July 2029", "5,000 employees", "EUR 1.5 billion"):
        assert fact in g4.detail
