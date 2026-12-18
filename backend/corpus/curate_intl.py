"""Build verbatim excerpts of non-bdlaws sources (ILO, Malaysia, EU, Bangladesh Bank).

Every excerpt is cut out of a downloaded official document (or a verbatim mirror of
one) between two literal markers, so no statute text is ever typed by hand. If a
marker is missing the build fails loudly instead of silently inventing text.

Sources (downloaded into corpus/raw/ by `python -m corpus.fetch_intl`):
  * ILO C029 / C095 / C181 - verbatim NORMLEX copies (lankalaw.net mirror; NORMLEX blocks bots)
  * Malaysia Employment Act 1955 - AGC updated text as at 1 Jan 2023 (hosted by MOHR/JTKSM)
  * Malaysia Minimum Wages Order 2024, P.U.(A) 376 - Federal Government Gazette
  * EU CSDDD 2024/1760 and GDPR 2016/679 - Publications Office CELLAR (official XHTML)
  * Bangladesh Bank GFET 2018 Vol-1 (BEPZA-hosted copy) and FE Circular 13/2020

Output: corpus/processed/intl_sections.jsonl
"""

from __future__ import annotations

import html
import json
import re
import zipfile
from datetime import date
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT = HERE / "processed" / "intl_sections.jsonl"

NORMLEX = "https://normlex.ilo.org/dyn/nrmlx_en/f?p=NORMLEXPUB:12100:0::NO::P12100_ILO_CODE:{code}"


def _ws(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


_cache: dict[str, str] = {}


def load(name: str) -> str:
    if name not in _cache:
        path = RAW / name
        if path.suffix == ".pdf":
            with pymupdf.open(path) as doc:
                text = " ".join(p.get_text() for p in doc)
        elif path.suffix == ".docx":
            xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
            text = html.unescape(re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n")))
        else:
            page = re.sub(r"<script.*?</script>|<style.*?</style>", " ", path.read_text(encoding="utf-8", errors="replace"), flags=re.S)
            text = html.unescape(re.sub(r"<[^>]+>", " ", page))
        for lig, plain in (("ﬃ", "ffi"), ("ﬄ", "ffl"), ("ﬀ", "ff"), ("ﬁ", "fi"), ("ﬂ", "fl")):
            text = text.replace(lig, plain)
        _cache[name] = _ws(text)
    return _cache[name]


def cut(name: str, start: str, end: str | None, occurrence: int = 0) -> str:
    text = load(name)
    idx = -1
    for _ in range(occurrence + 1):
        idx = text.find(start, idx + 1)
        if idx < 0:
            raise SystemExit(f"start marker not found in {name}: {start!r}")
    if end is None:
        return text[idx:].strip()
    j = text.find(end, idx + len(start))
    if j < 0:
        raise SystemExit(f"end marker not found in {name}: {end!r}")
    return text[idx:j].strip()


def table(name: str, page: int, index: int, title: str) -> str:
    """One table of a PDF, read cell by cell and written out row by row: "Title: Head: value | Head (sub-head): key: value; ...".

    Only the cells' own text is used (joined with ":", ";" and "|"), so nothing is typed by hand. The table must start with a
    row holding just `title`, then a row of column heads; a head spanning several columns (e.g. "Daily" over one column per
    number of working days) is followed by a sub-head row, a row of keys and a row of values. Anything else fails loudly.
    """
    with pymupdf.open(RAW / name) as doc:
        rows = [[_ws(c) if c else None for c in r] for r in doc[page].find_tables().tables[index].extract()]
    rows = [r for r in rows if any(r)]
    if rows[0][0] != title or any(rows[0][1:]):
        raise SystemExit(f"table {name} p.{page} #{index}: first row is not the title {title!r}: {rows[0]}")
    heads = [i for i, c in enumerate(rows[1]) if c]
    spans = [range(a, b) for a, b in zip(heads, [*heads[1:], len(rows[1])])]
    parts = []
    for cols in spans:
        head = rows[1][cols[0]]
        cells = [[r[c] for c in cols] for r in rows[2:]]
        if len(cols) == 1:
            vals = [c[0] for c in cells if c[0]]
            if len(vals) != 1:
                raise SystemExit(f"table {name}: column {head!r} has {len(vals)} values")
            parts.append(f"{head}: {vals[0]}")
            continue
        sub_head, keys, vals = cells[0][0], cells[1], cells[2]
        if not sub_head or any(cells[0][1:]) or not all(keys) or not all(vals):
            raise SystemExit(f"table {name}: column group {head!r} is not sub-head / keys / values: {cells}")
        parts.append(f"{head} ({sub_head}): " + "; ".join(f"{k}: {v}" for k, v in zip(keys, vals)))
    return f"{title}: " + " | ".join(parts)


def _law(common: dict, *sections: dict) -> list[dict]:
    """Several excerpts of one act: the act-level fields are shared, each section adds its own."""
    return [{**common, **sec} for sec in sections]


# the LRA translation's running page header ("Law No.: 2/2008 (Employment Act) Unofficial Translation Consolidated with ... 35")
MV_EA_PAGE_FURNITURE = r" ?Law No\.: 2/2008 \(Employment Act\) Unofficial Translation\W+Consolidated with Amendments by Labour Relations Authority \d+(?= |$)"
MV_EA_NOTE = (
    "Unofficial English translation by the Maldives' Labour Relations Authority, consolidated up to the Seventh Amendment (21 September 2022); "
    "the Dhivehi text prevails. The Eighth (September 2024) and Ninth (March 2026) Amendments are not in this text."
)
# what the President's Office said of them: presidency.gov.mv/Press/Article/31469 and /36329 (read 2026-12-18)
MV_EA_TERMINATION = MV_EA_NOTE + " The Ninth Amendment changed the termination procedures: check the current rule before relying on this section."
MV_EA_FOREIGNERS = MV_EA_NOTE + " The Eighth Amendment changed the rules on employing foreigners: check the current rule before relying on this section."
# the compilation's running page header and footnote links, which can fall inside a cut that crosses a page
# the AGC updated text's running page headers ("26 Laws of Malaysia ACT 265", "Employment 27") and one footnote about
# another Act that falls inside s.12 at a page break; none of it is part of a section
MY_EA_PAGE_FURNITURE = (
    r" \d+ Laws of Malaysia ACT 265| Employment \d+(?= )"
    r"| \*NOTE—The Children and Young Persons \(Employment\) Act 1966 \[Act 40 of 1966\] has since been revised as the Children and"
    r" Young Persons \(Employment\) Act 1966 \[Act 350\]\."
)
MY_EA = dict(jurisdiction="MY", act_key="MY-EA-1955", act="Employment Act 1955 (Act 265), Malaysia", year=1955, file="my_ea_mohr.pdf",
             url="https://jtksm.mohr.gov.my/sites/default/files/2023-11/Akta%20Kerja%201955%20(Akta%20265).pdf", via=None,
             packs=["my_employment"], drop=MY_EA_PAGE_FURNITURE,
             note="AGC updated text as at 1 January 2023, after the latest amendment by Act A1651 (in operation 1 January 2023). "
                  "The AGC says it is an updated text, not an authentic reprint.")

CEACR_PAGE_FURNITURE = (
    r" ?►Compilation of selected observations and direct requests of the Committee of Experts on the Application of Conventions"
    r" and Recommendations: Bangladesh \d+| ?\d+ https://www\.ilo\.org/\S+"
)

BH_NOTE ="Legislation & Legal Opinion Commission English version for reference (published May 2024); the Arabic text in the Official Gazette prevails."

SPECS = [
    # --- ILO ---------------------------------------------------------------------------
    dict(citation_id="ILO-C029-a2", jurisdiction="INTL", act_key="ILO-C029", act="Forced Labour Convention, 1930 (No. 29)",
         year=1930, section="2", heading="Definition of forced or compulsory labour", file="lk_c029.pdf",
         start="Article 2 1. For the purposes", end=" 2. Nevertheless", url=NORMLEX.format(code="C029"),
         via="https://lankalaw.net/wp-content/uploads/2024/12/C29-Forced-Labour-Convention-1930.pdf", packs=["ilo"]),
    dict(citation_id="ILO-C095-a8", jurisdiction="INTL", act_key="ILO-C095", act="Protection of Wages Convention, 1949 (No. 95)",
         year=1949, section="8", heading="Deductions from wages", file="lk_c095.pdf",
         start="Article 8 1. Deductions", end="Article 9", url=NORMLEX.format(code="C095"),
         via="https://lankalaw.net/wp-content/uploads/2024/12/C95-Protection-of-Wages-Convention-1949.pdf", packs=["ilo"]),
    dict(citation_id="ILO-C095-a9", jurisdiction="INTL", act_key="ILO-C095", act="Protection of Wages Convention, 1949 (No. 95)",
         year=1949, section="9", heading="Prohibition of deductions to obtain or retain employment", file="lk_c095.pdf",
         start="Article 9 Any deduction", end="Article 10", url=NORMLEX.format(code="C095"),
         via="https://lankalaw.net/wp-content/uploads/2024/12/C95-Protection-of-Wages-Convention-1949.pdf", packs=["ilo"]),
    dict(citation_id="ILO-C181-a7", jurisdiction="INTL", act_key="ILO-C181", act="Private Employment Agencies Convention, 1997 (No. 181)",
         year=1997, section="7", heading="No fees or costs to workers", file="lk_c181.pdf",
         start="Article 7 1. Private employment agencies", end="Article 8", url=NORMLEX.format(code="C181"),
         via="https://lankalaw.net/wp-content/uploads/2024/12/C181-Private-Employment-Agencies-Convention-1997.pdf", packs=["ilo"]),
    # added 2026-11-29 (spec 29 step 2.4): instruments Bangladesh has ratified, so the recruitment-fee and passport
    # risks rest on binding law first (C181 binds neither Bangladesh nor any destination)
    dict(citation_id="ILO-P029-a2", jurisdiction="INTL", act_key="ILO-P029", act="Protocol of 2014 to the Forced Labour Convention, 1930",
         year=2014, section="2", heading="Measures to prevent forced labour, including in recruitment", file="ilo_p029_ukts.pdf",
         start="ARTICLE 2 The measures to be taken for the prevention", end=" ARTICLE 3 Each Member",
         url="https://normlex.ilo.org/dyn/nrmlx_en/f?p=NORMLEXPUB:12100:0::NO::P12100_ILO_CODE:P029",
         via="https://assets.publishing.service.gov.uk/media/67e6c6434a226ab6c41b2052/TS_17.2025_Protocol_Forced_Labour_Convention.pdf",
         packs=["ilo"], note="Text as published in UK Treaty Series No. 17 (2025); the ILO adopted it on 11 June 2014."),
    dict(citation_id="UN-ICRMW-1990-a21", jurisdiction="INTL", act_key="UN-ICRMW-1990",
         act="International Convention on the Protection of the Rights of All Migrant Workers and Members of Their Families (1990)",
         year=1990, section="21", heading="No confiscation of identity documents", file="un_icrmw_untc.pdf",
         start="Article 21 It shall be unlawful for anyone", end=" Article 22 1. Migrant workers",
         url="https://treaties.un.org/Pages/ViewDetails.aspx?src=TREATY&mtdsg_no=IV-13&chapter=4&clang=_en",
         via="https://treaties.un.org/doc/Treaties/1990/12/19901218%2008-12%20AM/Ch_IV_13p.pdf",
         packs=["ilo"], note="Certified true copy held by the UN Secretary-General as depositary."),
    # --- Malaysia ------------------------------------------------------------------------
    dict(citation_id="MY-EA-1955-s24", jurisdiction="MY", act_key="MY-EA-1955", act="Employment Act 1955 (Act 265), Malaysia",
         year=1955, section="24", heading="Lawful deductions", file="my_ea_mohr.pdf",
         start="24. (1) No deductions shall be made", end="(9) The limitation in subsection (8)",
         url="https://jtksm.mohr.gov.my/sites/default/files/2023-11/Akta%20Kerja%201955%20(Akta%20265).pdf",
         via=None, packs=["my_employment"], note="AGC updated text as at 1 January 2023."),
    dict(citation_id="MY-MWO-2024-p3", jurisdiction="MY", act_key="MY-MWO-2024", act="Minimum Wages Order 2024, P.U.(A) 376 (Malaysia)",
         year=2024, section="3", heading="Minimum wages rates with effect from 1 February 2025", file="pua376.pdf",
         start="Minimum wages rates and rate of wages paid to employee based only on piece rate, tonnage, etc. with effect from 1 February 2025",
         end="Minimum wages rates and rate of wages paid to employee based only on piece rate, tonnage, etc. for the period",
         url="https://amcham.com.my/wp-content/uploads/PUA-376.pdf", via=None, packs=["my_employment"],
         # para 3(1)'s rate table heads the next page; the plain text flattens it ("Monthly Daily Hourly RM1,700 ... RM98.08"),
         # so it is read cell by cell and put back where 3(1) introduces it
         table=dict(page=6, index=0, title="Minimum Wages Rate", after="shall be as follows:"),
         drop=r" P\.U\. \(A\) 376 \d+(?= \()",  # the gazette's running page header, not part of the text
         note="Federal Government Gazette, 4 December 2024; revokes Minimum Wages Order 2022."),
    dict(citation_id="MY-EA-1955-s90B", jurisdiction="MY", act_key="MY-EA-1955", act="Employment Act 1955 (Act 265), Malaysia",
         year=1955, section="90B", heading="Forced labour", file="my_ea_mohr.pdf",
         start="90B. Any employer who threatens, deceives or forces an employee", end=" Employment 101",
         url="https://jtksm.mohr.gov.my/sites/default/files/2023-11/Akta%20Kerja%201955%20(Akta%20265).pdf",
         via=None, packs=["my_employment"], note="AGC updated text as at 1 January 2023."),
    # added 2026-11-13: the live Adversary raised notice, rest-day and hours risks on the Malaysia sample that no
    # Malaysian section in the corpus could ground (spec 18)
    dict(MY_EA, citation_id="MY-EA-1955-s12", section="12", heading="Notice of termination of contract",
         start="12. (1) Either party to a contract of service may at any time give", end=" Termination of contract without notice 13. (1)"),
    dict(MY_EA, citation_id="MY-EA-1955-s59", section="59", heading="Rest day",
         start="59. (1) Every employee shall be allowed in each week a rest day", end=" Work on rest day 60. (1)"),
    dict(MY_EA, citation_id="MY-EA-1955-s60A", section="60A", heading="Hours of work and working at night",
         start="60A. (1) Except as hereinafter provided, an employee shall not be required", end=" Task work 60B."),
    # added 2026-11-29 (spec 29 step 2.3): the Malaysia passport risk had no Malaysian offence to cite. The AGC portal
    # serves this reprint to a browser only, so fetch_intl lists it as a manual download.
    dict(citation_id="MY-PA-1966-s12", jurisdiction="MY", act_key="MY-PA-1966", act="Passports Act 1966 (Act 150), Malaysia",
         year=1966, section="12", heading="Offences", file="my_passports_agc.pdf",
         start="12. (1) Any person who", end=" Offence relating to procurement of passport, etc., for another person 12A.",
         url="https://lom.agc.gov.my/principal.php?type=updated", via=None, packs=["my_employment"],
         drop=r" Passports \d+(?= \()",  # the reprint's running page header, not part of the text
         note="Reprint (Act 150) incorporating all amendments up to 1 January 2006, published by the Commissioner of Law "
              "Revision. Check the AGC's current text for any later amendment."),
    # --- Saudi Arabia ------------------------------------------------------------------
    # HRSD's official English text, one Part per page (spec 33 step 1.1). The ids keep "2005" (rules, gold and fixtures cite
    # them); the record is today's text. Checked current: Art. 151 reads twelve weeks of maternity leave and Art. 53 caps
    # probation at 180 days, both from Royal Decree M/44. Page defects left as published: Art. 7's list skips (E) though its
    # paragraph 2 cites it; Art. 101 sits under a heading "Article 10:", so it is not cut. The 2005 WIPO translation
    # (sa_labor_wipo.html) stays in raw/ for the record.
    *_law(
        dict(jurisdiction="SA", act_key="SA-LABOR-2005", act="Labor Law, Royal Decree No. M/51 of 1426H, as amended (Saudi Arabia)", year=2005,
             via=None, packs=["sa_labour"],
             note="HRSD's official English text, which includes the amendments by Royal Decree M/44 in force from 19 February 2025 "
                  "(checked: Art. 151 twelve weeks of maternity leave, Art. 53 a 180-day probation cap); the Arabic text prevails."),
        dict(citation_id="SA-LABOR-2005-a7", section="7", heading="Who the Law does not cover (family members, domestic and agricultural workers, short tasks)", file="sa_labor_hrsd_p1.html", url="https://www.hrsd.gov.sa/en/node/5575978",
             start="Article 7:", end=" Article 8:"),
        dict(citation_id="SA-LABOR-2005-a9", section="9", heading="Arabic is mandatory for employment contracts and records", file="sa_labor_hrsd_p1.html", url="https://www.hrsd.gov.sa/en/node/5575978",
             start="Article 9:", end=" Article 10:"),
        dict(citation_id="SA-LABOR-2005-a37", section="37", heading="A non-Saudi worker's contract must be written and fixed-term", file="sa_labor_hrsd_p3.html", url="https://www.hrsd.gov.sa/en/node/5575987",
             start="Article 37:", end=" Article 38:"),
        dict(citation_id="SA-LABOR-2005-a40", section="40", heading="Employer bears recruitment, residence and work permit, transfer and return-ticket costs", file="sa_labor_hrsd_p3.html", url="https://www.hrsd.gov.sa/en/node/5575987",
             start="Article 40:", end=" Article 41:"),
        dict(citation_id="SA-LABOR-2005-a50", section="50", heading="What an employment contract is", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 50:", end=" Article 51:"),
        dict(citation_id="SA-LABOR-2005-a51", section="51", heading="The contract is written in two copies, one for each party", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 51:", end=" Article 52:"),
        dict(citation_id="SA-LABOR-2005-a52", section="52", heading="Standard contract template and its essential terms", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 52:", end=" Article 53:"),
        dict(citation_id="SA-LABOR-2005-a53", section="53", heading="Probation must be written in the contract; 180 days at most", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 53:", end=" Article 54:"),
        dict(citation_id="SA-LABOR-2005-a55", section="55", heading="End and renewal of a fixed-term contract", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 55:", end=" Article 56:"),
        dict(citation_id="SA-LABOR-2005-a61", section="61", heading="Employer's duties: no forced labour, no withheld wages, housing and transport", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 61:", end=" Article 62:"),
        dict(citation_id="SA-LABOR-2005-a64", section="64", heading="On termination: a certificate of service and the return of deposited documents", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 64:", end=" Second: Duties of Workers"),
        dict(citation_id="SA-LABOR-2005-a75", section="75", heading="Notice to end an indefinite contract", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 75:", end=" Article 76:"),
        dict(citation_id="SA-LABOR-2005-a77", section="77", heading="Compensation for ending a contract without a legitimate reason", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 77:", end=" Article 78:"),
        dict(citation_id="SA-LABOR-2005-a80", section="80", heading="When the employer may terminate without award, notice or compensation", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 80:", end=" Article 81:"),
        dict(citation_id="SA-LABOR-2005-a81", section="81", heading="When the worker may leave without notice and keep all rights", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 81:", end=" Article 82:"),
        dict(citation_id="SA-LABOR-2005-a84", section="84", heading="End-of-service award", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 84:", end=" Article 85:"),
        dict(citation_id="SA-LABOR-2005-a85", section="85", heading="End-of-service award on resignation", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 85:", end=" Article 86:"),
        dict(citation_id="SA-LABOR-2005-a87", section="87", heading="Full end-of-service award on force majeure and for women in set cases", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 87:", end=" Article 88:"),
        dict(citation_id="SA-LABOR-2005-a88", section="88", heading="Wages and dues settled within a week of the end of service", file="sa_labor_hrsd_p5.html", url="https://www.hrsd.gov.sa/en/node/5576001",
             start="Article 88:", end=" The beneficiary page is part"),
        dict(citation_id="SA-LABOR-2005-a90", section="90", heading="Wages paid in the official currency, on fixed dates", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 90:", end=" Article 91:"),
        dict(citation_id="SA-LABOR-2005-a92", section="92", heading="No deduction from wages without the worker's written consent, except listed cases", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 92:", end=" Article 93:"),
        dict(citation_id="SA-LABOR-2005-a93", section="93", heading="Deductions may not exceed half the wage", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 93:", end=" Article 94:"),
        dict(citation_id="SA-LABOR-2005-a94", section="94", heading="Unlawful deduction or late wages: the worker may claim", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 94:", end=" Article 95:"),
        dict(citation_id="SA-LABOR-2005-a98", section="98", heading="Working hours: eight a day or forty-eight a week", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 98:", end=" Article 99:"),
        dict(citation_id="SA-LABOR-2005-a104", section="104", heading="Weekly rest day", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 104:", end=" Article 105:"),
        dict(citation_id="SA-LABOR-2005-a107", section="107", heading="Overtime pay", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 107:", end=" Article 108:"),
        dict(citation_id="SA-LABOR-2005-a109", section="109", heading="Annual leave", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 109:", end=" Article 110:"),
        dict(citation_id="SA-LABOR-2005-a117", section="117", heading="Sick leave", file="sa_labor_hrsd_p6.html", url="https://www.hrsd.gov.sa/en/node/5576008",
             start="Article 117:", end=" Article 118:"),
        dict(citation_id="SA-LABOR-2005-a151", section="151", heading="Maternity leave", file="sa_labor_hrsd_p9.html", url="https://www.hrsd.gov.sa/en/node/5576027",
             start="Article 151:", end=" Article 152:"),
    ),
    # Regulation for Domestic Workers and Those in Similar Positions (spec 33 step 1.2): Labor Law Art. 7(1)(C) excludes
    # domestic workers, so a domestic contract is checked against this Regulation instead (router.decide). HRSD's English
    # PDF prints no decision number or date (its metadata says 2024-09-20), so the act name carries none. Page defects left
    # as published: Art. 24 reads "he/sher" and ends with a stray Arabic mark (outside the cut); page 2's "Classification"
    # header falls before Art. 1. Chapter headings sit between some articles, so those end markers include them.
    *_law(
        dict(jurisdiction="SA", act_key="SA-DOMESTIC-2024", act="Regulation for Domestic Workers and Those in Similar Positions (Saudi Arabia)",
             year=2024, file="sa_domestic_hrsd.pdf", url="https://www.hrsd.gov.sa/sites/default/files/2024-09/Regulation%20for%20Domestic%20Workers%20and%20Those%20in%20Similar%20Positions.pdf", via=None, packs=["sa_domestic"],
             note="HRSD's official English text, published September 2024; it does not state its decision number. The Arabic text prevails."),
        dict(citation_id="SA-DOMESTIC-2024-a1", section="1", heading="Definitions (who is a domestic worker, the domestic employer, domestic work)",
             start="Article 1:", end=" Article 2:"),
        dict(citation_id="SA-DOMESTIC-2024-a3", section="3", heading="Conditions or waivers against the Regulation are void",
             start="Article 3:", end=" Article 4:"),
        dict(citation_id="SA-DOMESTIC-2024-a5", section="5", heading="Claims time limit (twelve months)",
             start="Article 5:", end=" Article 6:"),
        dict(citation_id="SA-DOMESTIC-2024-a6", section="6", heading="Minimum age (twenty-one)",
             start="Article 6:", end=" Domestic Employment Contract Article 7:"),
        dict(citation_id="SA-DOMESTIC-2024-a7", section="7", heading="The domestic employment contract",
             start="Article 7:", end=" Article 8:"),
        dict(citation_id="SA-DOMESTIC-2024-a8", section="8", heading="What the contract must contain",
             start="Article 8:", end=" Probation Period Article 9:"),
        dict(citation_id="SA-DOMESTIC-2024-a9", section="9", heading="Probation period",
             start="Article 9:", end=" Work Regulation (Working Hours - Weekly Rest) Article 10:"),
        dict(citation_id="SA-DOMESTIC-2024-a10", section="10", heading="Daily working hours, breaks and daily rest",
             start="Article 10:", end=" Article 11:"),
        dict(citation_id="SA-DOMESTIC-2024-a11", section="11", heading="Weekly rest day",
             start="Article 11:", end=" Leaves and Healthcare Article 12:"),
        dict(citation_id="SA-DOMESTIC-2024-a12", section="12", heading="Leave after two years and the travel ticket home",
             start="Article 12:", end=" Article 13:"),
        dict(citation_id="SA-DOMESTIC-2024-a13", section="13", heading="Sick leave",
             start="Article 13:", end=" Article 14:"),
        dict(citation_id="SA-DOMESTIC-2024-a15", section="15", heading="Employer's obligations (recruitment costs and fees, passport, no violence or forced labour)",
             start="Article 15:", end=" Duties of the Domestic Worker Article 16:"),
        dict(citation_id="SA-DOMESTIC-2024-a17", section="17", heading="Wages paid in Saudi riyals",
             start="Article 17:", end=" Article 18:"),
        dict(citation_id="SA-DOMESTIC-2024-a18", section="18", heading="Monthly payment of wages",
             start="Article 18:", end=" Article 19:"),
        dict(citation_id="SA-DOMESTIC-2024-a20", section="20", heading="Deductions from wages (at most one-quarter)",
             start="Article 20:", end=" Termination of the Contract Article 21:"),
        dict(citation_id="SA-DOMESTIC-2024-a22", section="22", heading="End-of-service award",
             start="Article 22:", end=" Article 23:"),
        dict(citation_id="SA-DOMESTIC-2024-a23", section="23", heading="Settlement of wages and dues when service ends",
             start="Article 23:", end=" Compensation Article 24:"),
        dict(citation_id="SA-DOMESTIC-2024-a24", section="24", heading="When the worker bears the cost of return",
             start="Article 24:", end=" \u064d Article 25:"),  # the stray mark after Art. 24
        dict(citation_id="SA-DOMESTIC-2024-a25", section="25", heading="Compensation for termination without a legitimate reason",
             start="Article 25:", end=" Article 26:"),
        dict(citation_id="SA-DOMESTIC-2024-a26", section="26", heading="When the employer may terminate without award or compensation",
             start="Article 26:", end=" Article 27:"),
        dict(citation_id="SA-DOMESTIC-2024-a27", section="27", heading="When the worker may terminate and keep statutory rights",
             start="Article 27:", end=" Occupational Safety and Health Article 28:"),
        dict(citation_id="SA-DOMESTIC-2024-a29", section="29", heading="Penalties for domestic employers",
             start="Article 29:", end=" Article 30:"),
        dict(citation_id="SA-DOMESTIC-2024-a32", section="32", heading="The Ministry receives complaints",
             start="Article 32:", end=" Final Provisions Article 33:"),
    ),
    # --- United Arab Emirates ----------------------------------------------------------
    *_law(
        dict(jurisdiction="AE", act_key="AE-LABOUR-2021", act="Federal Decree-Law No. 33 of 2021 Regulating Labour Relations (UAE)", year=2021,
             file="ae_labour_fao.pdf", url="https://u.ae/en/information-and-services/jobs/employment-laws-and-regulations-in-the-private-sector",
             via="https://faolex.fao.org/docs/pdf/uae217212E.pdf", packs=["ae_labour"], status="amended",
             note="MOHRE English text of the 2021 Decree-Law, marked 'not an official translation' (the Arabic text prevails). "
                  "Later amended, including by Federal Decree-Laws 14/2022 and 20/2023."),
        dict(citation_id="AE-LABOUR-2021-a6", section="6", heading="Recruitment and employment of workers; no recruitment fees for workers",
             start="Article (6) Recruitment and Employment of Workers", end=" 5. Te Minister, in coordination"),
        dict(citation_id="AE-LABOUR-2021-a13", section="13", heading="Obligations of the employer (documents, repatriation)",
             start="Article (13) Employer’s Obligations", end="Article (14) Prohibition of Forced Labour"),
        dict(citation_id="AE-LABOUR-2021-a14", section="14", heading="Prohibition of forced labour",
             start="Article (14) Prohibition of Forced Labour", end=" 2. Sexual harassment"),
        dict(citation_id="AE-LABOUR-2021-a25", section="25", heading="Cases of deduction or withholding from the wage",
             start="Article (25) Cases of Deduction or Withhold", end="Article (26) Enabling the Worker to Work"),
        dict(citation_id="AE-LABOUR-2021-a51", section="51", heading="End-of-service benefits for full-time workers",
             start="Article (51) End of Service Benefits for Full-Time Workers", end=" 3. Te foreign worker shall be entitled to a benefit for parts"),
    ),
    # --- Qatar -------------------------------------------------------------------------
    *_law(
        dict(jurisdiction="QA", act_key="QA-LABOUR-2004", act="Labour Law, Law No. 14 of 2004 (Qatar)", year=2004,
             file="qa_labour_embassy.pdf", url="https://www.almeezan.qa/LawView.aspx?opt&LawID=3961&language=en",
             via="https://dev.alkarama.org/sites/default/files/2016-11/QTR_LabourLaw_EN_0.pdf", packs=["qa_labour"], status="amended",
             note="English translation distributed by the Embassy of Qatar (the Arabic text prevails). Amended since 2004, "
                  "including by Law No. 18 of 2020; check the consolidated text on Al Meezan."),
        dict(citation_id="QA-LABOUR-2004-a33", section="33", heading="Recruiters may not take recruitment fees from the worker",
             start="Article (33) The person who is licensed to recruit workers", end=" 2. To carry out in the office"),
        dict(citation_id="QA-LABOUR-2004-a54", section="54", heading="End-of-service gratuity",
             start="Article (54) In addition to any sums", end=" The worker's service shall be considered"),
        dict(citation_id="QA-LABOUR-2004-a57", section="57", heading="Employer returns the worker home at its own cost",
             start="Article (57) Upon termination of the service of the worker", end=" If the worker joins another employer"),
        dict(citation_id="QA-LABOUR-2004-a70", section="70", heading="Limits on attachment and deduction of wages",
             start="Article (70) Any part of the wage", end=" Article (71)"),
    ),
    # --- Oman --------------------------------------------------------------------------
    *_law(
        dict(jurisdiction="OM", act_key="OM-LABOUR-2023", act="Labour Law, Royal Decree 53/2023 (Oman)", year=2023,
             file="om_labour_decree.html", url="https://decree.om/2023/rd20230053/", via=None, packs=["om_labour"],
             note="Unofficial English translation published by Decree.om; the Arabic text in the Official Gazette prevails."),
        dict(citation_id="OM-LABOUR-2023-a5", section="5", heading="No compulsory or forced labour",
             start="Article 5 The employer is prohibited from imposing", end=" Article 6 It is not permitted"),
        dict(citation_id="OM-LABOUR-2023-a6", section="6", heading="Employer may not keep the worker's passport",
             start="Article 6 It is not permitted for the employer to keep the passport", end=" Article 7 The Arabic language"),
        dict(citation_id="OM-LABOUR-2023-a14", section="14", heading="Employer returns the non-Omani worker home",
             start="Article 14 The employer shall return the non-Omani worker", end=" Article 15 The minister shall issue"),
        dict(citation_id="OM-LABOUR-2023-a31", section="31", heading="No amounts may be charged to recruited workers",
             start="Article 31 It is prohibited to practise the activity of recruiting", end=" Article 32 It is prohibited to advertise"),
        dict(citation_id="OM-LABOUR-2023-a96", section="96", heading="Wages may be withheld only up to one-fourth",
             start="Article 96 It is not permitted to withhold or waive the wages", end=" Article 97 The right"),
    ),
    # --- Kuwait ------------------------------------------------------------------------
    *_law(
        dict(jurisdiction="KW", act_key="KW-LABOUR-2010", act="Law No. 6 of 2010 on Labour in the Private Sector (Kuwait)", year=2010,
             file="kw_labour_huembassy.pdf", url="https://kuwait.mfa.gov.hu/assets/03/54/68/2937dc434147a45919353f5d3aa861cc69e84dcf.pdf",
             via="https://web.archive.org/web/20240909223937/https://kuwait.mfa.gov.hu/assets/03/54/68/2937dc434147a45919353f5d3aa861cc69e84dcf.pdf",
             packs=["kw_labour"], status="amended",
             note="Unofficial English translation hosted by the Embassy of Hungary in Kuwait (archived copy); the Arabic text prevails. "
                  "Amended since 2010 (e.g. 2017-2018 changes to Articles 51 and 70)."),
        dict(citation_id="KW-LABOUR-2010-a10", section="10", heading="Employer bears the worker's return to his country",
             start="Article -10- The employer shall be prohibited from employing foreign labor", end="Article -11-"),
        dict(citation_id="KW-LABOUR-2010-a51", section="51", heading="End-of-service gratuity",
             start="Article -51- The laborer shall be entitled the end of service gratuity", end="Article -52-"),
        dict(citation_id="KW-LABOUR-2010-a59", section="59", heading="Limits on deductions from wages",
             start="Article -59-", end="Article -60-"),
    ),
    # --- Bahrain -----------------------------------------------------------------------
    *_law(
        dict(jurisdiction="BH", act_key="BH-LMRA-2006", act="Law No. 19 of 2006 Regulating the Labour Market (Bahrain)", year=2006,
             file="bh_lmra_lloc.docx", url="https://www.lloc.gov.bh/FullEn/K1906.docx", via=None, packs=["bh_labour"], note=BH_NOTE),
        dict(citation_id="BH-LMRA-2006-a23", section="23", heading="Work permits; no money may be taken from a worker for a permit or a job",
             start="Article (23) Work Permits", end="Article (24) Conditions and Procedures"),
    ),
    *_law(
        dict(jurisdiction="BH", act_key="BH-LABOUR-2012", act="Labour Law for the Private Sector, Law No. 36 of 2012 (Bahrain)", year=2012,
             file="bh_labour_lloc.docx", url="https://www.lloc.gov.bh/FullEn/K3612.docx", via=None, packs=["bh_labour"], note=BH_NOTE),
        dict(citation_id="BH-LABOUR-2012-a44", section="44", heading="Loan deductions limited to 10% of the wage",
             start="Article (44): (a) An employer shall not deduct", end="Article (45):"),
        dict(citation_id="BH-LABOUR-2012-a45", section="45", heading="Wages may be attached only up to 25%",
             start="Article (45): The wage due to a worker shall not be attached", end="Article (46):"),
        dict(citation_id="BH-LABOUR-2012-a116", section="116", heading="Leaving indemnity",
             start="Article (116): A worker who is not subject", end=" Article (117):"),
    ),
    # --- Maldives (spec 33 step 2.1): the LRA's consolidated English translation of the Employment Act. Its margin headings
    # come before each section number, so every end marker includes the next one. Left out on purpose: s.65 and 65-1 (work
    # permits and quotas), the subject of the Eighth Amendment, and the Minimum Wage Order 2021, which covers only "workers
    # other than expatriate employees" (coverage_gaps.yaml).
    *_law(
        dict(jurisdiction="MV", act_key="MV-EA-2008", act="Employment Act (Law No. 2/2008), Maldives", year=2008, file="mv_employment_lra.pdf",
             url="https://lra.gov.mv/employment-act-2-2008-english", via=None, packs=["mv_employment"], status="amended",
             note=MV_EA_NOTE, drop=MV_EA_PAGE_FURNITURE),
        dict(citation_id="MV-EA-2008-s2", section="2", heading="Who the Act covers; contract terms that cut its rights are void",
             start="2. (a) With the exception of those areas", end=" Chapter 2 Fundamental Principles"),
        dict(citation_id="MV-EA-2008-s3", section="3", heading="Forced employment is prohibited",
             start="3. (a) No person shall be compelled", end=" Non- discrimination 4. (a)"),
        dict(citation_id="MV-EA-2008-s4", section="4", heading="Non-discrimination",
             start="4. (a) It is prohibited to discriminate", end=" Contravention of Fundamental Principles 5. (a)"),
        dict(citation_id="MV-EA-2008-s13", section="13", heading="The written employment agreement, its contents and the worker's copy",
             start="13. (a) Unless otherwise provided herein", end=" Probation 14. (a)"),
        dict(citation_id="MV-EA-2008-s14", section="14", heading="Probation (at most three months)",
             start="14. (a) The employment agreement can specify", end=" Job Description 15. (a)"),
        dict(citation_id="MV-EA-2008-s20", section="20", heading="Absence: only the pay for the time missed may be deducted",
             start="20. (a) Employer shall not impose", end=" Prohibition of Dismissal without Reasonable Cause 21. (a)"),
        dict(citation_id="MV-EA-2008-s22", section="22", heading="Notice before dismissal",
             start="22. (a) Except in the circumstances specified in Section 23", end=" Dismissal without Notice 23. (a)", note=MV_EA_TERMINATION),
        dict(citation_id="MV-EA-2008-s25", section="25", heading="Payment in lieu of notice",
             start="25. Employment can be terminated without notice provided", end=" Resignation 26. (a)", note=MV_EA_TERMINATION),
        dict(citation_id="MV-EA-2008-s26", section="26", heading="Resignation after the employer's breach counts as dismissal",
             start="26. (a) The employee shall be afforded", end=" Establishing Cause for Dismissal 27. In any", note=MV_EA_TERMINATION),
        dict(citation_id="MV-EA-2008-s28", section="28", heading="Complaint to the Tribunal about a dismissal (three months)",
             start="28. (a) The employee has the right to submit", end=" Legal Redress for Employees Dismissed without Reasonable Cause 29. (a)", note=MV_EA_TERMINATION),
        dict(citation_id="MV-EA-2008-s32", section="32", heading="Weekly hours limit and weekly rest day",
             start="32. (a) No employee shall be required to work more than 48", end=" Determination of Maximum Working Hours per Day 33. The"),
        dict(citation_id="MV-EA-2008-s34", section="34", heading="Who is exempt from the hours and overtime rules",
             start="34. (a) The following persons shall be exempt", end=" Right to Leave Workplace after Working Hours 34-1. (a)"),
        dict(citation_id="MV-EA-2008-s34-1", section="34-1", heading="The right to leave the workplace or island after working hours",
             start="34-1. (a) An employer shall not compel", end=" Meal Time 35. (a)"),
        dict(citation_id="MV-EA-2008-s35", section="35", heading="Meal breaks",
             start="35. (a) No employer shall require", end=" Time for Prayer and Break Time 36. (a)"),
        dict(citation_id="MV-EA-2008-s36", section="36", heading="Prayer and rest breaks",
             start="36. (a) Every employee shall be allowed 15 minutes", end=" Overtime 37. (a)"),
        dict(citation_id="MV-EA-2008-s37", section="37", heading="Overtime pay",
             start="37. (a) Employees shall not be required to work overtime", end=" Working on a Public Holiday 38. An"),
        dict(citation_id="MV-EA-2008-s38", section="38", heading="Work on a public holiday",
             start="38. An employee required to work normal hours", end=" Leave Entitlements Annual Leave 39. Unless"),
        dict(citation_id="MV-EA-2008-s39", section="39", heading="Annual leave (thirty days)",
             start="39. Unless otherwise provided herein, upon", end=" Not Working when on Leave 40. An"),
        dict(citation_id="MV-EA-2008-s42", section="42", heading="Sick leave",
             start="42. (a) The employer is required to grant", end=" Maternity Leave 43. (a)"),
        dict(citation_id="MV-EA-2008-s50", section="50", heading="When and how salary is paid",
             start="50. (a) Except for salary to be paid", end=" Ramadan Allowance 51. (a)"),
        dict(citation_id="MV-EA-2008-s54", section="54", heading="Statement of salary and deductions",
             start="54. (a) The employer shall provide a statement", end=" Prohibited Actions in Relation to Salary 55. (a)"),
        dict(citation_id="MV-EA-2008-s55", section="55", heading="Salary: what the employer may not do, and the only deductions allowed",
             start="55. (a) No employer shall, (1) require", end=" Providing a Retail Outlet for Employees 56. (a)"),
        dict(citation_id="MV-EA-2008-s57", section="57", heading="Final payment within seven days",
             start="57. The employer shall settle all payments", end=" Formulating Regulations on taking Administrative Action", note=MV_EA_TERMINATION),
        dict(citation_id="MV-EA-2008-s66", section="66", heading="A foreign worker may complain to the Tribunal",
             start="66. Complaints may be lodged at the Tribunal, by or on behalf", end=" Chapter 6 Employment Agencies", note=MV_EA_FOREIGNERS),
        dict(citation_id="MV-EA-2008-s67", section="67", heading="What an employment agency is",
             start="67. \"Employment Agency\" means", end=" Registration and Operation 68. (a)"),
        dict(citation_id="MV-EA-2008-s70", section="70", heading="Employment agencies may not charge the worker any fee",
             start="70. The employment agency may charge a fee", end=" Complaints 71. (a)"),
        dict(citation_id="MV-EA-2008-s71", section="71", heading="Complaints about an employment agency, and its penalties",
             start="71. (a) Any complaints in connection", end=" Chapter 7 Training"),
        dict(citation_id="MV-EA-2008-s75", section="75", heading="Workplace safety at the employer's cost",
             start="75. The employer shall implement measures", end=" Standard for Accommodation of Employees 75-1. (a)"),
        dict(citation_id="MV-EA-2008-s75-1", section="75-1", heading="Standards for accommodation the employer provides",
             start="75-1. (a) Standards for accommodation facilities", end=" Obligations of the Employees 76. The"),
    ),
    # --- Singapore ---------------------------------------------------------------------
    dict(citation_id="SG-EFMA-1990-s22A", jurisdiction="SG", act_key="SG-EFMA-1990", act="Employment of Foreign Manpower Act 1990 (Singapore)",
         year=1990, section="22A", heading="No money may be taken from a foreign employee for getting or keeping a job", file="sg_efma_s22a.html",
         start="22A. —(1) A person must not deduct", end=" (3) Any person who deducts",
         url="https://sso.agc.gov.sg/Act/EFMA1990?ProvIds=pr22A-", via=None, packs=["sg_labour"], note="Singapore Statutes Online, current version."),
    dict(citation_id="SG-EA-1968-s32", jurisdiction="SG", act_key="SG-EA-1968", act="Employment Act 1968 (Singapore)",
         year=1968, section="32", heading="Deductions not to exceed prescribed limit", file="sg_ea_s32.html",
         start="32. —(1) The total amount of all deductions", end=" Singapore Statutes Online FAQs",
         url="https://sso.agc.gov.sg/Act/EmA1968?ProvIds=pr32-", via=None, packs=["sg_labour"], note="Singapore Statutes Online, current version."),
    dict(citation_id="SG-PA-2007-s47", jurisdiction="SG", act_key="SG-PA-2007", act="Passports Act 2007 (Singapore)",
         year=2007, section="47(5)", heading="Offence to keep another person's foreign travel document", file="sg_pa_s47.html",
         start="(5) If — ( a ) a person has or retains possession", end=" (6) If",
         url="https://sso.agc.gov.sg/Act/PA2007?ProvIds=pr47-", via=None, packs=["sg_labour"], note="Singapore Statutes Online, current version."),
    # --- voluntary recruitment standards (not law) ---------------------------------------
    *_law(
        dict(jurisdiction="INTL", act_key="STD-ILO-FAIR-2019", act="ILO General Principles and Operational Guidelines for Fair Recruitment (2019)",
             year=2019, file="std_ilo_fair.pdf", url="https://www.ilo.org/publications/general-principles-and-operational-guidelines-fair-recruitment-and",
             via="https://respect.international/wp-content/uploads/2019/07/General-Principles-and-Operational-Guidelines-for-Fair-Recruitment-and-Definition-of-Recruitment-Fees-and-Related-Costs.pdf",
             packs=["std_recruitment"], kind="standard", note="Non-binding ILO guidance adopted by a tripartite meeting of experts."),
        dict(citation_id="STD-ILO-FAIR-2019-p7", section="7", heading="No recruitment fees or related costs for workers",
             start="7. No recruitment fees or related costs should be charged to, or otherwise borne by, workers or jobseekers.", end=" 8. The terms and conditions"),
        dict(citation_id="STD-ILO-FAIR-2019-p8", section="8", heading="Clear written contracts; no contract substitution",
             start="8. The terms and conditions of a worker’s employment should be specified", end=" 9. Workers’ agreements"),
        dict(citation_id="STD-ILO-FAIR-2019-p11", section="11", heading="Identity documents must not be retained",
             start="11. Freedom of workers to move within a country or to leave a country should be respected.", end=" 12. Workers should be free"),
        dict(citation_id="STD-ILO-FAIR-2019-p12", section="12", heading="Freedom to end the job and return home",
             start="12. Workers should be free to terminate their employment", end=" 13. Workers, irrespective"),
    ),
    dict(citation_id="STD-EPP-LGRR", jurisdiction="INTL", act_key="STD-EPP", act="Employer Pays Principle (Leadership Group for Responsible Recruitment)",
         year=2016, section="policy commitment", heading="No worker should pay for a job", file="std_epp_lgrr.pdf",
         start="The policy commitment should reflect the Employer Pays Principle", end=" • The commitment should clearly expl",
         url="https://www.ihrb.org/employerpays/the-employer-pays-principle", via=None, packs=["std_recruitment"], kind="standard",
         note="Voluntary industry commitment; from the Leadership Group's 'Six Steps to Responsible Recruitment' guide."),
    dict(citation_id="STD-RBA-2024-A1", jurisdiction="INTL", act_key="STD-RBA-2024", act="Responsible Business Alliance Code of Conduct 8.0 (2024)",
         year=2024, section="A.1", heading="Prohibition of forced labor (documents, fees, contracts)", file="std_rba_8.pdf",
         start="1) Prohibition of Forced Labor Forced labor in any form", end=" 2) Young Workers",
         url="https://www.responsiblebusiness.org/code-of-conduct/", via="https://www.responsiblebusiness.org/media/docs/RBACodeofConduct8.0_English.pdf",
         packs=["std_recruitment"], kind="standard", note="Industry code binding RBA members and their suppliers by contract; in effect from 1 January 2024."),
    # --- ILO supervisory comments (CEACR observations on Bangladesh; interpretive, not binding) ---
    *_law(
        dict(jurisdiction="INTL", file="ilo_ceacr_bd_2024.pdf", packs=["ilo_supervisory"], kind="supervisory",
             via="https://tradefordecentwork.ilo.org/wp-content/uploads/2024/09/Compilation-of-selected-observations-and-direct-requests-of-the-Committee-of-Experts-on-the-Application-of-Conventions-and-Recommendations-Bangladesh.pdf",
             drop=CEACR_PAGE_FURNITURE,
             note="Observation of the ILO Committee of Experts on the Application of Conventions and Recommendations (CEACR), from the ILO's own compilation (2024). Interpretive, not binding; a later comment may exist on NORMLEX."),
        dict(citation_id="ILO-CEACR-C087-2023-EPZ", act_key="ILO-CEACR-C087-2023",
             act="ILO CEACR Observation on Convention No. 87 (Freedom of Association), Bangladesh, adopted 2023", year=2023, section="EPZ",
             heading="Right to organise in export processing zones", url=NORMLEX.format(code="C087"),
             start="Right to organize in export processing zones. In its previous comment",
             end=" In its previous comment, the Committee also encouraged the Government to continue to review the inspection framework"),
        dict(citation_id="ILO-CEACR-C098-2023-EPZ", act_key="ILO-CEACR-C098-2023",
             act="ILO CEACR Observation on Convention No. 98 (Right to Organise and Collective Bargaining), Bangladesh, adopted 2023", year=2023,
             section="EPZ", heading="Protection against anti-union discrimination in export processing zones", url=NORMLEX.format(code="C098"),
             start="Protection of workers in export-processing zones (EPZs) against acts of anti-union discrimination.",
             end=" The Committee also requested the Government to provide its observations on the allegations"),
        dict(citation_id="ILO-CEACR-C029-2021-FL", act_key="ILO-CEACR-C029-2021",
             act="ILO CEACR Observation on Convention No. 29 (Forced Labour), Bangladesh, adopted 2021", year=2021, section="2",
             heading="Forced labour practices", url="https://www.ilo.org/dyn/normlex/en/f?p=1000:13100:0::NO:13100:P13100_COMMENT_ID,P13100_COUNTRY_ID:4116528,103500",
             start="2. Forced labour practices. The Committee previously noted",
             end=" The Committee is raising other matters in a request addressed directly"),
    ),
    # --- EU ------------------------------------------------------------------------------
    dict(citation_id="EU-CSDDD-2024-a10", jurisdiction="EU", act_key="EU-CSDDD-2024",
         act="Directive (EU) 2024/1760 on corporate sustainability due diligence (CSDDD)", year=2024, section="10",
         heading="Preventing potential adverse impacts", file="cellar_02024L1760-20260318.xhtml",
         start="Article 10 Preventing potential adverse impacts", end=" 3. Companies may take",
         url="https://eur-lex.europa.eu/eli/dir/2024/1760/oj", via="http://publications.europa.eu/resource/celex/02024L1760-20260318",
         packs=["eu_dd"], status="amended",
         # spec 29 step 2.5: the consolidated text after Omnibus I; Art. 10 reads the same as the 2024 text
         note="Consolidated text as at 18 March 2026, after Directive (EU) 2026/470 (Omnibus I); Art. 10 is unchanged. The Directive "
              "is in force, but Member States have until 26 July 2028 to transpose it and apply it from 26 July 2029, so no company is "
              "bound by it yet. It will reach only very large companies: EU companies with more than 5,000 employees and a net worldwide "
              "turnover above EUR 1.5 billion, and non-EU companies with a net turnover above EUR 1.5 billion in the Union (Art. 2)."),
    dict(citation_id="EU-GDPR-2016-a44", jurisdiction="EU", act_key="EU-GDPR-2016", act="Regulation (EU) 2016/679 (GDPR)", year=2016,
         section="44", heading="General principle for transfers", file="cellar_32016R0679.xhtml",
         start="Article 44 General principle for transfers", end="Article 45 Transfers on the basis",
         url="https://eur-lex.europa.eu/eli/reg/2016/679/oj", via="http://publications.europa.eu/resource/celex/32016R0679", packs=["eu_data"]),
    # --- Bangladesh Bank (FX) ----------------------------------------------------------
    dict(citation_id="BD-GFET-2018-ch8p13", jurisdiction="BD", act_key="BD-GFET-2018",
         act="Guidelines for Foreign Exchange Transactions 2018, Vol-1 (Bangladesh Bank)", year=2018, section="Ch.8 para 13",
         heading="Prescribed period within which payment should be received", file="gfet2018.pdf",
         start="13. Prescribed period within which payment should be received", end="(b) Permissible period for repatriation",
         url="https://bepza.gov.bd/public/storage/upload/content-file/GFET-2018.pdf", via=None, packs=["bd_fx"]),
    dict(citation_id="BD-FENOTIF-1977-p2", jurisdiction="BD", act_key="BD-FENOTIF-1977",
         act="Bangladesh Bank Notification No. FE 1/77-BB (16 April 1977) under FER Act 1947", year=1977, section="2",
         heading="Full export value to be paid within four months of shipment", file="gfet2018.pdf",
         start="2. For export of goods to any country an amount representing the full export value", end=" 3. An amount representing",
         url="https://bepza.gov.bd/public/storage/upload/content-file/GFET-2018.pdf", via=None, packs=["bd_fx"],
         note="Reproduced as GFET 2018 Appendix 3/5."),
    dict(citation_id="BD-FECIRC-2020-13-p2a", jurisdiction="BD", act_key="BD-FECIRC-2020-13",
         act="Bangladesh Bank FE Circular No. 13 (19 March 2020)", year=2020, section="02(a)",
         heading="Extension of realisation period of export proceeds", file="fe_circ_2020_13.pdf",
         start="(a) ADs may allow exporters to extend the tenure", end="(b) ADs may allow importers",
         url="https://www.bb.org.bd/mediaroom/circulars/circulars.php", via="https://cdn5.ogrlegal.com/files/forex/fepd/mar192020fepd13e.pdf",
         packs=["bd_fx"], note="Time-bound COVID-era relaxation; check whether still in effect."),
]


def main() -> None:
    out = []
    for s in SPECS:
        text = cut(s["file"], s["start"], s["end"])
        if s.get("extra_start"):
            text += " " + cut(s["file"], s["extra_start"], s["extra_end"])
        if s.get("drop"):
            text = re.sub(s["drop"], "", text)
        if s.get("table"):
            t = s["table"]
            if text.count(t["after"]) != 1:
                raise SystemExit(f"{s['citation_id']}: table anchor {t['after']!r} must occur exactly once")
            text = text.replace(t["after"], f"{t['after']} {table(s['file'], t['page'], t['index'], t['title'])}")
        out.append(
            {
                "citation_id": s["citation_id"],
                "jurisdiction": s["jurisdiction"],
                "act_key": s["act_key"],
                "act": s["act"],
                "act_en": s["act"],
                "year": s["year"],
                "section": s["section"],
                "heading": s["heading"],
                "text": text,
                "lang": "en",
                "url": s["url"],
                "act_url": s["url"],
                "source": s.get("via") or s["url"],
                "retrieved_at": date.fromtimestamp((RAW / s["file"]).stat().st_mtime).isoformat(),  # when the file was downloaded
                "status": s.get("status", "in_force"),
                "superseded_by": None,
                "amendment_notes": [s["note"]] if s.get("note") else [],
                "packs": s["packs"],
                "kind": s.get("kind", "law"),
            }
        )
        print(f"{s['citation_id']:<24} {len(text):>5} chars  {text[:70]}…")
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    print(f"wrote {len(out)} records -> {OUT}")


if __name__ == "__main__":
    main()
