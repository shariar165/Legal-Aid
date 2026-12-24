"""Word files (.docx) as text, the way the page reads.

python-docx's `paragraph.text` leaves out what a contract often stands on: Word's automatic numbers ("3." is not in the
text at all), tables, text typed into form fields, and tracked insertions. A salary table or a numbered clause was then
missing from the analysis without a word. This walks the document's own XML instead: every paragraph and table row in
order, with its number written out. Tracked deletions stay out.
"""

from __future__ import annotations

import io
import re
import zipfile

from ain.agents.pii import announces

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"  # a second copy of a text box
_SKIP = {f"{W}{t}" for t in ("pPr", "rPr", "tblPr", "tblGrid", "trPr", "tcPr", "sectPr", "sdtPr", "del", "moveFrom", "instrText", "delText")} | {_FALLBACK}
CELL_CHARS = 120  # a longer cell is a column of running text (a bilingual contract), not a value
ROW_NUMBER = re.compile(r"\d{1,3}[.)।]?")
# Bangla typed for the old Bijoy fonts (SutonnyMJ and its family): the file holds Latin letters that only look Bangla in
# that font. The Unicode versions are named ...OMJ
ANSI_BANGLA = re.compile(r"(?<!O)MJ\b")
CODE_CELL = re.compile(r"(?<![^\s|])([A-Z]{2,3}|Tk\.?|৳|\$) \| (?=\d)")  # "SAR | 1,000": the currency has its own column
MAX_UNZIPPED = 60 * 1024 * 1024
MAX_TAGS = 800_000  # in all its XML: the longest contract Jukti takes has 480,000 when every word is styled by itself


def oversized(data: bytes) -> bool:
    """Whether the file unzips to more than a contract ever holds, asked before it is opened: 200 KB of empty paragraphs
    took 2.7 GB of memory."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        parts = z.infolist()
        return sum(p.file_size for p in parts) > MAX_UNZIPPED or sum(z.read(p).count(b"<") for p in parts) > MAX_TAGS


def read(data: bytes) -> tuple[str, float]:
    """The document's text, one line for each paragraph and table row, and the share of it typed in an old Bijoy font.
    Raises whatever python-docx raises on a file it cannot open."""
    import docx

    d = docx.Document(io.BytesIO(data))
    return "\n".join(_lines(d.element.body, _Numbers(d.part))), _ansi_share(d)


def _ansi_share(d) -> float:
    def font(el) -> str | None:
        fonts = el.find(f".//{W}rFonts") if el is not None else None
        return fonts.get(f"{W}ascii") if fonts is not None else None

    styles = {s.get(f"{W}styleId"): s for s in d.part.styles.element.iter(f"{W}style")}
    default = font(styles.get("Normal")) or font(d.part.styles.element.find(f"{W}docDefaults")) or ""
    old = total = 0
    for p in d.element.body.iter(f"{W}p"):
        own = font(styles.get(_val(p, "pPr/pStyle"))) or default
        for r in p.iter(f"{W}r"):
            n = sum(len(t.text or "") for t in r.iter(f"{W}t"))
            total += n
            old += n if ANSI_BANGLA.search(font(r.find(f"{W}rPr")) or own) else 0
    return old / total if total else 0.0


def _lines(parent, numbers: _Numbers) -> list[str]:
    out: list[str] = []
    for el in parent:
        if _left_out(el):
            continue
        if el.tag == f"{W}p":
            boxes: list = []
            body, number = _inline(el, boxes), numbers.next(el)  # an empty line of a list is counted too, as in Word
            out.append(f"{number} {body}" if number and body.strip() else body)
            for box in boxes:
                out += _lines(box, numbers)
        elif el.tag == f"{W}tbl":
            out += _table(el, numbers)
        else:  # form fields (w:sdt), tracked insertions and other wrappers: what they hold
            out += _lines(el, numbers)
    return out


def _left_out(el) -> bool:
    """Formatting, tracked deletions, comments in the XML, and a form field nobody filled in ("Click to enter text")."""
    if not isinstance(el.tag, str) or el.tag in _SKIP:
        return True
    return el.tag == f"{W}sdt" and el.find(f"{W}sdtPr/{W}showingPlcHdr") is not None


def _table(tbl, numbers: _Numbers) -> list[str]:
    """One line for each row: "Basic salary: RM 1,200" for a name and its value, "a | b | c" for more cells. Columns of
    running text are kept one after the other."""
    out: list[str] = []
    head: list[str] | None = None
    for tr in _inside(tbl, "tr"):
        cells = [[line.strip() for line in _lines(tc, numbers) if line.strip()] for tc in _inside(tr, "tc")]
        if any(len(c) > 1 or (c and len(c[0]) > CELL_CHARS) for c in cells):
            out += [line for c in cells for line in c]
            continue
        row = [c[0] if c else "" for c in cells]
        # "Name: Karim Uddin", from the cell before it or the column's heading: without its label the PII Shield cannot
        # know a name in a table
        values = []
        for i, v in enumerate(row):
            label = next((h for h in (row[i - 1] if i else "", head[i] if head and len(head) == len(row) else "") if announces(h, v)), None)
            if label and i and label == row[i - 1]:
                values[-1] = f"{label.rstrip(' :')}: {v}"
            elif v:
                values.append(f"{label.rstrip(' :')}: {v}" if label else v)
        head = head or row
        if len(values) == 2 and sum(map(bool, row)) == 2:
            name = values[0] if ROW_NUMBER.fullmatch(values[0]) else values[0].rstrip(" :") + ":"
            out.append(f"{name} {values[1]}")
        elif values:
            out.append(CODE_CELL.sub(r"\1 ", " | ".join(values)))
    return out


def _inside(el, tag: str):
    """The rows of a table or the cells of a row, also those inside a form field or a tracked insertion."""
    for child in el:
        if child.tag == f"{W}{tag}":
            yield child
        elif not _left_out(child):
            yield from _inside(child, tag)


def _inline(parent, boxes: list) -> str:
    """A paragraph's own text. Text boxes anchored in it are put aside in `boxes`: they are blocks of their own."""
    out = []
    for el in parent:
        if _left_out(el):
            continue
        name = el.tag.removeprefix(W)
        if name == "t":
            out.append(el.text or "")
        elif name == "tab":
            out.append("\t")
        elif name in ("br", "cr"):
            out.append("" if el.get(f"{W}type") in ("page", "column") else "\n")
        elif name == "noBreakHyphen":
            out.append("-")
        elif name == "txbxContent":
            boxes.append(el)
        else:
            out.append(_inline(el, boxes))
    return "".join(out)


# ------------------------------------------------------------------ automatic numbers


def _val(el, path: str) -> str | None:
    found = el.find("/".join(f"{W}{p}" for p in path.split("/"))) if el is not None else None
    return None if found is None else found.get(f"{W}val")


def _letters(n: int) -> str:
    return chr(97 + (n - 1) % 26) * ((n - 1) // 26 + 1)  # Word goes z, aa, bb


def _roman(n: int) -> str:
    out = ""
    for value, sign in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        out, n = out + sign * (n // value), n % value
    return out


_FORMATS = {
    "lowerLetter": _letters, "upperLetter": lambda n: _letters(n).upper(),
    "lowerRoman": _roman, "upperRoman": lambda n: _roman(n).upper(),
    "decimalZero": lambda n: f"{n:02d}", "none": lambda n: "",
}


class _Numbers:
    """Counts numbered paragraphs the way Word does: one counter for each level of a list, set back to its start when a
    higher level moves on, and shared by every list built on the same definition."""

    def __init__(self, part) -> None:
        self.styles = {s.get(f"{W}styleId"): s for s in part.styles.element.iter(f"{W}style")}
        try:
            root = part.numbering_part.element
        except (KeyError, NotImplementedError):  # no numbering in this file (python-docx cannot make one either)
            root = None
        self.definitions = {a.get(f"{W}abstractNumId"): a for a in root.iter(f"{W}abstractNum")} if root is not None else {}
        self.lists = {n.get(f"{W}numId"): n for n in root.iter(f"{W}num")} if root is not None else {}
        self.counts: dict[str, dict[int, int]] = {}
        self.restarted: set[tuple[str, int]] = set()

    def next(self, p) -> str:
        """The number Word prints before this paragraph, or "" for an unnumbered or bulleted one."""
        num_id, level = self._of(p)
        definition = self._definition(num_id)
        lvl = self._level(definition, level)
        if lvl is None or _val(lvl, "numFmt") == "bullet":
            return ""
        counts = self.counts.setdefault(definition.get(f"{W}abstractNumId"), {})
        for i in range(level + 1):  # a level that was never shown stands at its start ("2.1" right after "1.")
            restart = self._restart(num_id, i)
            if restart is not None:
                counts[i] = restart - (i == level)
            elif i not in counts:
                counts[i] = int(_val(self._level(definition, i), "start") or 1) - (i == level)
        counts[level] += 1
        for deeper in [i for i in counts if i > level]:
            del counts[deeper]
        shown = _val(lvl, "lvlText") or ""
        for i in range(level + 1):
            fmt = "decimal" if lvl.find(f"{W}isLgl") is not None else _val(self._level(definition, i), "numFmt")
            shown = shown.replace(f"%{i + 1}", _FORMATS.get(fmt or "", str)(counts[i]))
        return shown.strip()

    def _of(self, p) -> tuple[str | None, int]:
        """(list id, level) from the paragraph itself, else from its style or a style that one is based on."""
        num_id, level = _val(p, "pPr/numPr/numId"), _val(p, "pPr/numPr/ilvl")
        style_id, seen = _val(p, "pPr/pStyle"), set()
        while num_id is None and style_id in self.styles and style_id not in seen:
            seen.add(style_id)
            style = self.styles[style_id]
            num_id, level = _val(style, "pPr/numPr/numId"), level or _val(style, "pPr/numPr/ilvl")
            if num_id is not None and level is None:  # a heading style: the list's level names the style, not the other way
                levels = self._definition(num_id)
                level = next((lv.get(f"{W}ilvl") for lv in (levels if levels is not None else []) if _val(lv, "pStyle") == style_id), None)
            style_id = _val(style, "basedOn")
        return num_id, int(level or 0)

    def _definition(self, num_id: str | None):
        """The list's definition; one that only points to a list style is followed to the style's own."""
        d = self.definitions.get(_val(self.lists.get(num_id), "abstractNumId"))
        if d is not None and (link := _val(d, "numStyleLink")) in self.styles:
            d = self.definitions.get(_val(self.lists.get(_val(self.styles[link], "pPr/numPr/numId")), "abstractNumId"), d)
        return d

    @staticmethod
    def _level(definition, level: int):
        return next((lv for lv in definition if lv.tag == f"{W}lvl" and lv.get(f"{W}ilvl") == str(level)), None) if definition is not None else None

    def _restart(self, num_id: str, level: int) -> int | None:
        """The number a list was told to start again from ("Restart at 1"), the first time it is met."""
        if (num_id, level) in self.restarted:
            return None
        self.restarted.add((num_id, level))
        for o in self.lists[num_id].iter(f"{W}lvlOverride"):
            if o.get(f"{W}ilvl") == str(level) and (start := _val(o, "startOverride")) is not None:
                return int(start)
        return None
