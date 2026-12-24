"""DOCX export of the memorandum, with the verification ledger as an appendix."""

from __future__ import annotations

import io
import re
from datetime import date
from pathlib import Path

from docx import Document as Docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from ain.models import AnalysisResult
from ain.naming import amount, for_reading, label

MARK = {"verified": "✔ verified", "partial": "⚠ partial", "dropped": "✘ dropped"}
SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
LEDGER_WIDTHS = (0.30, 0.25, 0.15, 0.15, 0.15)  # claim, citation, gates, result, source: none under 15% (spec 29 step 5.6)


def doc_title(r: AnalysisResult) -> str:
    """The document's own heading (its first short line with letters), else its file name made readable."""
    for line in r.document.text.splitlines():
        t = line.strip().strip("#*").strip()
        if 4 <= len(t) <= 90 and re.search(r"[A-Za-zঀ-৿]{3}", t):
            return t
    return Path(r.document.name).stem.replace("_", " ").strip().capitalize() or r.document.name


def _page_numbers(d) -> None:
    """'Page N of M' in the footer of every page."""
    p = d.sections[0].footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for text, field in (("Page ", "PAGE"), (" of ", "NUMPAGES")):
        p.add_run(text)
        run = p.add_run()
        for kind in ("begin", "instr", "end"):
            if kind == "instr":
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = field
            else:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), kind)
            run._r.append(el)


def _fixed_widths(table, fractions, total_twips: int = 9638) -> None:
    """Fixed column widths over the text width: Word otherwise squeezes a column to its shortest text."""
    tbl = table._tbl
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl.tblPr.append(layout)
    widths = [int(total_twips * f) for f in fractions]
    for col, w in zip(tbl.tblGrid.findall(qn("w:gridCol")), widths):
        col.set(qn("w:w"), str(w))
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            tcw = cell._tc.get_or_add_tcPr().get_or_add_tcW()
            tcw.set(qn("w:w"), str(w))
            tcw.set(qn("w:type"), "dxa")


def _short_cite(r: AnalysisResult, cid: str) -> str:
    """The desk's short label, with who is bound by an international instrument: "ILO C181 · Art. 7 (BD ✗ · MY ✗)"."""
    short = (r.citation_short or {}).get(cid)
    name = short.en if short else cid
    rat = r.ratification.get(cid)
    if rat:
        name += " (" + " · ".join(f"{p.country} {'✓' if p.ratified else '✗'}" for p in rat.parties) + ")"
    return name


_CONTROL = {i: None for i in range(32) if chr(i) not in "\n\t\r"}


def _printable(value):
    """Without control characters: Word files cannot hold them, and a model's answer or a file's name now and then does."""
    if isinstance(value, str):
        return value.translate(_CONTROL)
    if isinstance(value, dict):
        return {k: _printable(v) for k, v in value.items()}
    return [_printable(v) for v in value] if isinstance(value, list) else value


def memo_docx(r: AnalysisResult) -> bytes:
    r = for_reading(AnalysisResult.model_validate(_printable(r.model_dump())))
    d = Docx()
    style = d.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    _page_numbers(d)
    d.add_heading("Legal Risk Memorandum", level=0)
    # a lawyer's memo header (spec 29 step 5.6)
    head = d.add_table(rows=4, cols=2)
    for row, (k, v) in zip(head.rows, (
        ("To", r.memo.prepared_for),
        ("From", "Jukti (যুক্তি): multi-agent analysis with verified citations. Decision support, not legal advice."),
        ("Date", date.today().strftime("%d %B %Y")),
        ("Re", doc_title(r)),
    )):
        row.cells[0].text, row.cells[1].text = k, v
        row.cells[0].paragraphs[0].runs[0].bold = True
    _fixed_widths(head, (0.12, 0.88))

    if r.unfinished:  # before anything else: what is missing from this memo
        d.add_paragraph().add_run("This review is not complete.").bold = True
        for n in r.unfinished:
            d.add_paragraph(n.en, style="List Bullet")

    # page 1: every risk on one table, so the memo reads at a glance before the analysis
    sections = {v.claim.citation_id: v.section for v in r.ledger if v.section}
    live = sorted((k for k in r.risks if k.status != "dropped"), key=lambda k: SEV_ORDER.get(k.severity, 9))
    if live:
        d.add_heading("Risks at a glance", level=1)
        t = d.add_table(rows=1, cols=5)
        t.style = "Light Grid Accent 1"
        for cell, h in zip(t.rows[0].cells, ("#", "Risk", "Severity", "Law", "Fix")):
            cell.text = h
        for n, k in enumerate(live, 1):
            law = next((v for v in r.ledger if v.claim.risk_id == k.id and v.verdict != "dropped" and v.section), None)
            row = t.add_row().cells
            row[0].text, row[1].text, row[2].text = str(n), k.title.en, k.severity.capitalize()
            row[3].text = _short_cite(r, law.claim.citation_id) if law else "-"
            row[4].text = k.action.en or "-"
        _fixed_widths(t, (0.05, 0.33, 0.12, 0.25, 0.25))
        for row in t.rows:
            for cell in row.cells:
                for par in cell.paragraphs:
                    for run in par.runs:
                        run.font.size = Pt(9)

    d.add_heading("Executive summary", level=1)
    d.add_paragraph(r.memo.executive_summary)
    d.add_paragraph(r.memo.summary_bn)
    d.add_heading("Applicable law", level=1)
    d.add_paragraph(r.memo.jurisdiction_note)

    bound = r.ratification  # who is bound by each international instrument cited

    def cite(cid: str) -> str:
        name = label(sections[cid]).en
        return f"{name} ({bound[cid].note.en.rstrip('.')})" if cid in bound else name
    risks = {k.id: k for k in r.risks}
    for n, issue in enumerate(r.memo.issues, 1):
        risk = risks.get(issue.risk_id)
        d.add_heading(f"{n}. {issue.heading}", level=1)
        if risk:
            meta = d.add_paragraph()
            meta.add_run(f"Severity: {risk.severity.upper()}   Origin: {risk.origin}").italic = True
            if risk.clash:
                meta.add_run(f"\nValid abroad, void in BD: {risk.clash}").italic = True
            if risk.bench:
                b = risk.bench
                head = f"split {b.vote}" if b.agreement == "split" else b.vote
                sev = f" (severity {b.severity_range})" if b.severity_range else ""
                meta.add_run(f"\nVirtual Bench {head}{sev}: {b.majority_opinion}").italic = True
                meta.add_run("\nJudges by lens: " + "; ".join([f"{o.lens or o.name} ({o.name}): {o.severity}" for o in b.opinions] + [f"{n}: no opinion" for n in b.no_opinion])).italic = True
                if b.human_review and not b.dissent:
                    meta.add_run(f"\nFlagged for human review: {b.review_reason}.").italic = True
                if b.dissent:
                    meta.add_run(f"\nDissent: {b.dissent}" + (" (flagged for human review)" if b.human_review else "")).italic = True
        for title, body in (("Issue", issue.issue), ("Rule", issue.rule), ("Application", issue.application), ("Conclusion", issue.conclusion)):
            para = d.add_paragraph()
            para.add_run(f"{title}. ").bold = True
            para.add_run(body)
        cites = [cite(c) for c in issue.citation_ids if c in sections]
        if cites:
            d.add_paragraph("Authorities: " + "; ".join(cites))
        if issue.mitigation_clause:
            q = d.add_paragraph()
            q.add_run("Suggested replacement clause: ").bold = True
            q.add_run(issue.mitigation_clause).italic = True

    if r.wage:
        w = r.wage
        d.add_heading("Wage calculation", level=1)
        d.add_paragraph(
            f"Promised {w.currency} {amount(w.promised)}; deductions {w.currency} {amount(w.monthly_deductions)} per month ({w.pct_deducted}%); "
            f"take-home {w.currency} {amount(w.net)}."
            + (f" Legal minimum {w.currency} {amount(w.minimum_wage)}." if w.minimum_wage else "")
            + (" Salary confirmed by the user." if w.confirmed_by_user else "")
        )

    d.add_heading("Caveats", level=1)
    for c in r.memo.caveats:
        d.add_paragraph(c, style="List Bullet")

    d.add_page_break()
    d.add_heading("Appendix - Verification Ledger", level=1)
    t = d.add_table(rows=1, cols=5)
    t.style = "Light Grid Accent 1"
    for cell, h in zip(t.rows[0].cells, ("Claim", "Citation", "Gates (E/F/J/C)", "Result", "Source")):
        cell.text = h
    for v in r.ledger:
        row = t.add_row().cells
        row[0].text = v.claim.proposition[:300]
        row[1].text = cite(v.claim.citation_id) if v.section else v.claim.citation_id
        row[2].text = " / ".join(g.status for g in v.gates)
        row[3].text = MARK[v.verdict] + (f"\n{v.note}" if v.note else "")
        row[4].text = v.section.url if v.section else "-"
        if v.verdict == "dropped":
            for par in row[3].paragraphs:
                for run in par.runs:
                    run.font.color.rgb = RGBColor(0xB4, 0x23, 0x18)
    _fixed_widths(t, LEDGER_WIDTHS)
    foot = d.add_paragraph(f"Generated by Jukti · mode {r.llm_mode} · {r.stats.verified} verified / {r.stats.partial} partial / {r.stats.dropped} dropped claims")
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
