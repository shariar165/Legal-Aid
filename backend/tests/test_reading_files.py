"""Reading a file (spec 37): what a person sends is read whole, or the run stops and says why. A page nobody could read must
never come back as "no danger found"."""

import io
import sys
import zipfile

import docx
import pymupdf
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from PIL import Image

from ain import config
from ain.agents import ingestion, word
from ain.agents.pii import find_pii, redact

TEXT = ("EMPLOYMENT CONTRACT\nPlace of work: Selangor, Malaysia. Recruiting agency: Dhaka.\n1. Salary. The basic salary is RM 1,200 per month.\n"
        "2. Passport. The Employer keeps the passport.\n")


@pytest.fixture(autouse=True)
def lite_server(monkeypatch, tmp_path):
    """The hosted server: no EasyOCR, and nothing in the photo cache."""
    monkeypatch.setitem(sys.modules, "easyocr", None)
    monkeypatch.setattr(ingestion, "_reader", None)
    monkeypatch.setattr(config, "OCR_CACHE_DIR", tmp_path)


def photo(w=1240, h=1754, color="white", fmt="PNG", **kw) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, fmt, **kw)
    return buf.getvalue()


def pdf(*pages, **save) -> bytes:
    """A page is its text, None for a blank one, or a function that draws on it."""
    d = pymupdf.open()
    for p in pages:
        page = d.new_page()
        if callable(p):
            p(page)
        elif p:
            page.insert_textbox((50, 50, 550, 800), p, fontsize=11)
    return d.tobytes(**save)


def scan(page) -> None:
    page.insert_image(page.rect, stream=photo())


def signature(page) -> None:
    page.insert_text((50, 60), "Signed: ______")
    page.insert_image((400, 600, 500, 700), stream=photo(200, 200, "blue"))


def docx_file(build) -> bytes:
    d = docx.Document()
    build(d)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def table(d, *rows) -> None:
    t = d.add_table(rows=0, cols=len(rows[0]))
    for row in rows:
        for cell, value in zip(t.add_row().cells, row):
            cell.text = value


def code_of(data: bytes, name: str) -> str:
    with pytest.raises(ingestion.Unreadable) as e:
        ingestion.build_document(data, name)
    assert str(e.value)[0].isupper() and str(e.value).endswith(".")  # written for the person
    return e.value.code


# ------------------------------------------------------------------ files that cannot be read


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("scan.pdf", lambda: pdf(scan), "scan"),
        ("one scanned page.pdf", lambda: pdf(TEXT, scan), "scan"),
        ("locked.pdf", lambda: pdf(TEXT, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"), "locked"),
        ("not a pdf.pdf", lambda: b"hello, this is no PDF at all", "unreadable"),
        ("empty.pdf", lambda: b"", "unreadable"),
        ("blank.pdf", lambda: pdf(None), "no_text"),
        ("cut.docx", lambda: docx_file(lambda d: d.add_paragraph(TEXT))[:2000], "unreadable"),
        ("text.docx", lambda: TEXT.encode(), "unreadable"),
        ("old word.docx", lambda: ingestion.OLE + b"\0" * 600, "unreadable"),
        ("locked.docx", lambda: ingestion.OLE + b"\0" * 600 + "EncryptedPackage".encode("utf-16-le"), "locked"),
        ("empty.txt", lambda: b"", "no_text"),
        ("spaces.txt", lambda: b"  \n \n", "no_text"),
        ("photo.jpg", lambda: photo(fmt="JPEG"), "ocr_unavailable"),
        ("too long.txt", lambda: b"The Worker works. " * 20_000, "too_long"),
    ],
)
def test_a_file_that_cannot_be_read_says_why(name, data, code):
    assert code_of(data(), name) == code


def test_the_server_without_ocr_never_decodes_a_strangers_photo(monkeypatch):
    monkeypatch.setattr(Image, "open", lambda *a, **kw: pytest.fail("decoded"))
    assert code_of(b"\x00" * 100, "photo.png") == "ocr_unavailable"


def test_a_broken_photo_on_a_server_with_ocr(monkeypatch):
    monkeypatch.setattr(ingestion, "_ocr_reader", lambda: None)
    assert code_of(photo(fmt="JPEG")[:500], "photo.jpg") == "ocr_unreadable"
    assert code_of(b"\0\0\0\x18ftypheic" + b"\0" * 500, "renamed.jpg") == "ocr_unreadable"


def test_a_photo_taken_sideways_is_turned_upright():
    exif = Image.Exif()
    exif[0x0112] = 6  # "turn 90° to the right": how a phone stores a portrait photo
    assert ingestion._open_photo(photo(400, 200, fmt="JPEG", exif=exif)).size == (200, 400)


def test_text_typed_in_a_bijoy_font_is_refused_and_a_unicode_one_is_read():
    def typed(font):
        def build(d):
            for _ in range(5):
                d.add_paragraph().add_run("wbtqvMcÎ: Avcbvi gvwmK †eZb 25,000 UvKv|").font.name = font
            d.add_paragraph(TEXT.splitlines()[2])

        return docx_file(build)

    assert code_of(typed("SutonnyMJ"), "x.docx") == "old_font"
    for font in ("SutonnyOMJ", "Nikosh"):
        assert ingestion.build_document(typed(font), "x.docx")[0].text
    assert word.read(docx_file(lambda d: d.add_paragraph(TEXT)))[1] == 0


# ------------------------------------------------------------------ files that used to be refused, or read wrong


@pytest.mark.parametrize("pages", [(TEXT, None), (None, TEXT), (TEXT, signature)], ids=["blank last page", "blank first page", "a signature on its own page"])
def test_a_page_with_nothing_to_read_does_not_stop_a_pdf(pages):
    doc, facts, _ = ingestion.build_document(pdf(*pages), "x.pdf")
    assert doc.pages == 2 and facts.salary_amount == 1200


@pytest.mark.parametrize("size, side", [((595, 842), 2339), ((2480, 3508), 3400)], ids=["A4", "a phone app's page"])
def test_a_page_is_drawn_no_larger_than_ocr_can_use(monkeypatch, size, side):
    drawn = []

    def reader(data):
        drawn.append(max(Image.open(io.BytesIO(data)).size))
        return [ingestion.OcrLine("1. The salary is RM 1,200 per month.", 0.9)]

    monkeypatch.setattr(ingestion, "ocr_available", lambda: True)
    monkeypatch.setattr(ingestion, "ocr_image", reader)
    d = pymupdf.open()
    scan(d.new_page(width=size[0], height=size[1]))
    assert ingestion.extract(d.tobytes(), "scan.pdf").text.startswith("1. The salary")
    assert side - 60 < drawn[0] <= side + 1  # a phone app's page would be 9,744 at 200 dpi


def test_the_server_without_ocr_does_not_draw_a_scan(monkeypatch):
    monkeypatch.setattr(ingestion, "_page_picture", lambda page: pytest.fail("the page was drawn"))
    assert code_of(pdf(scan), "scan.pdf") == "scan"


def test_a_small_word_file_that_unzips_to_a_huge_one_is_not_opened(monkeypatch):
    src, buf = zipfile.ZipFile(io.BytesIO(docx_file(lambda d: d.add_paragraph(TEXT)))), io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for part in src.infolist():
            out.writestr(part, src.read(part).replace(b"<w:sectPr", b"<w:p/>" * 1_000_000 + b"<w:sectPr"))
    assert len(buf.getvalue()) < 100_000
    monkeypatch.setattr(word, "read", lambda data: pytest.fail("the file was opened"))
    assert code_of(buf.getvalue(), "contract.docx") == "too_long"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be"])
def test_a_text_file_in_any_encoding_windows_saves(docs, encoding):
    text = (docs / "migrant_my_contract.txt").read_text(encoding="utf-8")
    doc, facts, _ = ingestion.build_document(text.encode(encoding), "x.txt")
    assert doc.text == text and facts.salary_amount == 1200


def test_an_ansi_text_file_keeps_its_quotes():
    doc, _, _ = ingestion.build_document((TEXT + "The Employer’s decision is final.").encode("cp1252"), "x.txt")
    assert "Employer’s" in doc.text


def test_stray_control_characters_are_dropped():
    doc, _, _ = ingestion.build_document((TEXT + "\x07A\x00B\x0cnext page").encode(), "x.txt")
    assert doc.text.endswith("AB\nnext page")


# ------------------------------------------------------------------ Word


def _numbered(d, text: str, level: int, num_id: int = 90) -> None:
    p = d.add_paragraph(text)
    p._p.get_or_add_pPr().append(parse_xml(f'<w:numPr {nsdecls("w")}><w:ilvl w:val="{level}"/><w:numId w:val="{num_id}"/></w:numPr>'))


def _list_definition(d) -> None:
    root = d.part.numbering_part.element
    levels = "".join(
        f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{text}"/></w:lvl>'
        for i, (fmt, text) in enumerate([("decimal", "%1."), ("decimal", "%1.%2"), ("lowerLetter", "(%3)")])
    )
    root.find(qn("w:num")).addprevious(parse_xml(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="90">{levels}</w:abstractNum>'))
    root.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="90"><w:abstractNumId w:val="90"/></w:num>'))
    override = '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>'
    root.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="91"><w:abstractNumId w:val="90"/>{override}</w:num>'))


def test_words_own_numbers_become_clause_numbers():
    """They are not in a paragraph's text, so a contract numbered by Word used to be one clause. Checked against
    LibreOffice's text export of the same file."""

    def build(d):
        _list_definition(d)
        d.add_paragraph("EMPLOYMENT CONTRACT")
        _numbered(d, "Position. The Worker works in Selangor, Malaysia.", 0)
        _numbered(d, "Salary. The basic salary is RM 1,200 per month.", 0)
        _numbered(d, "It is paid on the 7th.", 1)
        _numbered(d, "It is paid by bank:", 1)
        _numbered(d, "in ringgit;", 2)
        _numbered(d, "", 0)  # Word counts an empty line too
        _numbered(d, "Passport. The Employer keeps the passport.", 0)
        _numbered(d, "Kept in the safe.", 1)
        d.add_paragraph("A line with no number.")
        _numbered(d, "First line of the schedule.", 0, num_id=91)

    doc, facts, _ = ingestion.build_document(docx_file(build), "x.docx")
    starts = [line.split(" ")[0] for line in doc.text.splitlines() if line]
    assert starts == ["EMPLOYMENT", "1.", "2.", "2.1", "2.2", "(a)", "4.", "4.1", "A", "1."]
    assert facts.salary_amount == 1200 and next(c for c in doc.clauses if c.id == facts.fact_clauses["salary"]).text.startswith("2. Salary")


def test_the_built_in_list_style_is_numbered_and_bullets_are_not():
    def build(d):
        for text, style in (("One", "List Number"), ("Two", "List Number"), ("a point", "List Bullet"), ("Three", "List Number")):
            d.add_paragraph(text, style=style)

    assert word.read(docx_file(build))[0].splitlines() == ["1. One", "2. Two", "a point", "3. Three"]


def test_a_salary_and_a_deduction_in_a_table_are_read():
    def build(d):
        d.add_paragraph(TEXT.splitlines()[1])
        table(d, ("Basic salary", "RM 1,200"), ("Contract period", "24 months"), ("Deduction for hostel", "RM 700 per month"))

    doc, facts, _ = ingestion.build_document(docx_file(build), "x.docx")
    assert "Basic salary: RM 1,200" in doc.text
    assert (facts.salary_amount, facts.contract_months, [(d.label, d.amount) for d in facts.deductions]) == (1200, 24, [("hostel", 700)])


def test_a_bilingual_table_reads_one_column_after_the_other():
    en, bn = "1. Salary. " + "The Employer shall pay the Worker on time. " * 5, "১. বেতন। " + "মালিক সময়মতো বেতন দেবেন। " * 5
    text, _ = word.read(docx_file(lambda d: table(d, (en, bn))))
    assert text.splitlines() == [en.strip(), bn.strip()]


def test_tracked_changes_form_fields_and_text_boxes():
    w = nsdecls("w")

    def build(d):
        p = d.add_paragraph("The salary is RM ")
        p._p.append(parse_xml(f'<w:del {w} w:id="1" w:author="x"><w:r><w:delText>1,500</w:delText></w:r></w:del>'))
        p._p.append(parse_xml(f'<w:ins {w} w:id="2" w:author="x"><w:r><w:t>1,200</w:t></w:r></w:ins>'))
        end = d.element.body.sectPr
        end.addprevious(parse_xml(f'<w:sdt {w}><w:sdtPr/><w:sdtContent><w:p><w:r><w:t>Place of work: Selangor</w:t></w:r></w:p></w:sdtContent></w:sdt>'))
        end.addprevious(parse_xml(f'<w:p {w}><w:r><w:t>Agent:</w:t></w:r><w:sdt><w:sdtPr><w:showingPlcHdr/></w:sdtPr><w:sdtContent><w:r><w:t>Click to enter text.</w:t></w:r></w:sdtContent></w:sdt></w:p>'))
        box = "<w:txbxContent><w:p><w:r><w:t>In a box: fee RM 3,000.</w:t></w:r></w:p></w:txbxContent>"
        end.addprevious(parse_xml(
            f'<w:p {w} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><w:r><mc:AlternateContent>'
            f'<mc:Choice Requires="wps">{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback></mc:AlternateContent></w:r></w:p>'))

    text, _ = word.read(docx_file(build))
    assert [x for x in text.splitlines() if x] == ["The salary is RM 1,200", "Place of work: Selangor", "Agent:", "In a box: fee RM 3,000."]


def test_a_plain_word_file_reads_as_python_docx_reads_it():
    def build(d):
        d.add_heading("Contract", 1)
        for i in range(1, 5):
            d.add_paragraph(f"{i}. Clause {i} with\ta tab and\na line break.")

    data = docx_file(build)
    assert word.read(data)[0] == "\n".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs)


def test_names_in_a_word_table_reach_the_shield_with_their_label():
    """Tables were not read before, so their names never left either. Now they are read, and hidden."""

    def build(d):
        table(d, ("Sl", "Name of Worker", "Passport No.", "Trade", "Basic salary"), ("1", "Karim Uddin", "EB0123456", "Welder", "SR 1,200"))
        d.add_paragraph("")
        table(d, ("Name", "Rahim Mia", "Date of Birth", "12/03/1990"), ("Father's Name", "Abdul Jalil", "Mobile", "+966 50 123 4567"), ("Basic salary", "SR 1,000", "Hours", "8"))
        d.add_paragraph("")
        table(d, ("নাম", "করিম উদ্দিন"), ("পিতার নাম", "আব্দুল জলিল"), ("বেতন", "১,২০০ রিয়াল"))

    r = redact(word.read(docx_file(build))[0])
    for secret in ("Karim", "Rahim", "Jalil", "EB0123456", "1990", "123 4567", "করিম", "জলিল"):
        assert secret not in r.text, secret
    for kept in ("Welder", "SR 1,200", "Basic salary | SR 1,000 | Hours | 8", "বেতন: ১,২০০ রিয়াল"):
        assert kept in r.text, kept
    assert find_pii(r.text) == []
