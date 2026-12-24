"""PII Shield: redacts personal identifiers before any text leaves the machine.

Detection works on a digit-normalised copy of the text (Bangla digits -> ASCII). The
translation is one character to one character, so match offsets apply to the original.
The same value always maps to the same placeholder, so cross-references survive.
`find_pii` is also used by the LLM layer as a last-line guard on every outbound payload.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from ain.models import PrivacyReceipt, Redaction

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
PLACEHOLDER_RE = re.compile(r"\[[A-Z]+_\d+\]")

# What stands between a label and its value: a colon, the visarga typed for one ("নামঃ করিম", more common than the colon in
# Bangla forms), a table's cell border. A hyphen only after an English label: "নাম-ঠিকানা" is one word, and in the law.
_COLON = r"\s*(?:\([^()\n]{0,30}\)\s*)?[:：ঃ|]\s*"  # "Name (as in passport): "
_SEP = r"\s*(?:\([^()\n]{0,30}\)\s*)?[:：ঃ|\-]\s*"
_NO = r"(?:\s*(?:no\.?|number|#|নং|নম্বর))"

_NAME_EN = (
    r"name|full name|worker'?s? name|employee'?s? name|name of (?:the )?(?:worker|employee|applicant|candidate)|"
    r"father'?s name|mother'?s name|spouse'?s? name|husband'?s name|wife'?s name|guardian'?s name|nominee|next of kin|emergency contact(?: person| name)?"
)
_NAME_BN = r"নাম|পিতা|মাতা|স্বামী|স্ত্রী|অভিভাবক|নমিনি"
_ADDR_EN = r"address|permanent address|present address|home address|vill(?:age)?\.?|upazila|dist(?:rict)?\.?"
_ADDR_BN = r"ঠিকানা|গ্রাম|ডাকঘর|থানা|উপজেলা|জেলা"
_DOB = r"date of birth|d\.?o\.?b\.?|birth date|জন্ম তারিখ"
_ACCT = rf"bank account{_NO}?|account{_NO}|a/c{_NO}?|হিসাব নম্বর|ব্যাংক হিসাব"
_PASS = rf"passport{_NO}?|পাসপোর্ট{_NO}?"
_NID = rf"nid{_NO}?|national id{_NO}?|জাতীয় পরিচয়পত্র{_NO}?|এনআইডি{_NO}?"
_CARD = r"iqama|civil id|emirates id|visa|work permit|residence permit|smart card|birth certificate|birth registration|জন্ম নিবন্ধন|ভিসা"
_PHONE = rf"mobile|phone|telephone|tel\.?|cell|whatsapp|contact{_NO}|মোবাইল|ফোন"
# two to five capitalised words that are not a phrase of the contract ("Any Worker holding a permit", "Basic Salary")
_PART = (
    r"(?!(?:Passport|Salary|Address|Date|Nationality|Position|Trade|Number|No|Father|Mother|Age|Sex|Gender|Occupation|Designation|"
    r"Country|Phone|Mobile|Email|Signature|Worker|Employee|Employer|Company|Agency|Contract|Agreement)\b)[A-Z][A-Za-z.'-]+"
)
_PERSON = rf"(?<![A-Za-z])(?!(?:The|Any|Each|Every|An?|No|All|Such|This)\b){_PART}(?:[ \t]+(?:bin[ \t]+|binti[ \t]+|al[ \t]+)?{_PART}){{1,4}}"
_PERSON_BN = r"[\u0980-\u09ff.]+(?:[ \t]+[\u0980-\u09ff.]+){1,4}"
_KIN = r"s/o|d/o|w/o|c/o|son of|daughter of|wife of"
# a Bangla name in running text ends where the sentence goes on, so after the title and one word only words that end names count
_TITLE_BN = r"মোঃ|মো\.|মোসাঃ|মোছাঃ|মোসাম্মৎ"
_LAST_BN = (
    r"উদ্দিন|উদ্দীন|আলী|আলি|হোসেন|হোসাইন|ইসলাম|রহমান|মি(?:\u09df|\u09af\u09bc)া|মিঞা|খান|আহমেদ|আহমদ|শেখ|মোল্লা|হক|সরকার|চৌধুরী|তালুকদার|হাওলাদার|"
    r"শিকদার|মন্ডল|মণ্ডল|প্রামানিক|আলম|হাসান|কবির|বেগম|খাতুন|আক্তার|আখতার|সুলতানা|বিবি|পারভীন|নাহার"
)

PATTERNS: list[tuple[str, re.Pattern[str], int]] = [
    ("EMAIL", re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]+"), 0),
    ("PHONE", re.compile(r"(?<![\d])(?:\+?880[\s-]?1\d{3}[\s-]?\d{3}[\s-]?\d{3}|01[3-9]\d{2}[\s-]?\d{3}[\s-]?\d{3}|\+?60[\s-]?1\d[\s-]?\d{3,4}[\s-]?\d{4})(?![\d])"), 0),
    ("PHONE", re.compile(r"\+(?:[\s\-.()]*\d){9,15}(?!\d)"), 0),  # any other country's: "+966 50 123 4567"
    ("PHONE", re.compile(rf"(?i)(?<![A-Za-z])(?:{_PHONE}){_NO}?{_COLON}(\+?\d[\d\s\-()]{{6,18}}\d)"), 1),
    ("PASSPORT", re.compile(rf"(?i)(?:{_PASS})\s*[:：ঃ|#\-]?\s*([A-Z]{{1,2}}\s?\d{{7,8}})"), 1),
    ("PASSPORT", re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,2}\d{7,8}(?![A-Za-z0-9])"), 0),
    ("NID", re.compile(rf"(?i)(?:{_NID})\s*[:：ঃ|#\-]?\s*(\d[\d\s]{{8,20}}\d)"), 1),
    ("NID", re.compile(rf"(?i)(?<![A-Za-z])(?:{_CARD})(?:{_NO}(?:{_SEP})?\s*|{_COLON})([A-Z]{{0,3}}\d[\d\s\-]{{5,24}}\d)"), 1),
    ("NID", re.compile(r"(?<!\d)(?<!\d[,.])(?:\d{17}|\d{13}|\d{10})(?!\d|[,.]\d)"), 0),
    ("ACCOUNT", re.compile(rf"(?i)(?:{_ACCT})\s*[:：ঃ|#\-]?\s*([\d][\d\s-]{{6,24}}\d)"), 1),
    ("ACCOUNT", re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?(?![A-Za-z0-9])"), 0),  # IBAN
    ("DOB", re.compile(rf"(?i)(?:{_DOB}){_SEP}([^\n,;|]{{4,}})"), 1),
    ("DOB", re.compile(rf"(?i)(?:{_DOB})\s+(\d{{1,2}}[\s/.\-](?:\d{{1,2}}|[A-Za-z]{{3,9}})[\s/.,\-]+\d{{2,4}})"), 1),
    ("ADDRESS", re.compile(rf"(?im)(?:^|\b)(?:(?:{_ADDR_EN}){_SEP}|(?:{_ADDR_BN}){_COLON})([^\n|]{{4,}})"), 1),
    ("NAME", re.compile(rf"(?im)(?:^|\b)(?:(?:{_NAME_EN}){_SEP}|(?:{_NAME_BN}){_COLON})([^\n,;()|]{{2,}})"), 1),
    # a PDF form: the value on its own line, under its label
    ("NAME", re.compile(rf"(?m)^[ \t]*(?i:{_NAME_EN})[ \t]*\n[ \t]*({_PERSON})[ \t]*$"), 1),
    ("NAME", re.compile(rf"(?m)^[ \t]*(?:\S+[ \t]+)?নাম[ \t]*\n[ \t]*({_PERSON_BN})[ \t]*$"), 1),
    ("NAME", re.compile(r"\b(?:Mr|Mrs|Ms|Md|Mst|Mohammad|Mohammed)\.?[ \t]+[A-Z][a-z]+(?:[ \t][A-Z][a-z]+){0,3}"), 0),
    ("NAME", re.compile(rf"(?<![\u0980-\u09ff])(?:(?:{_TITLE_BN})[ \t]*[\u0980-\u09ff]+(?:[ \t]+(?:{_LAST_BN})){{0,2}}|জনাব[ \t]+[\u0980-\u09ff]+(?:[ \t]+(?:{_LAST_BN})){{1,2}})"), 0),
    ("NAME", re.compile(rf"\b(?i:{_KIN})\.?[ \t]+({_PERSON})"), 1),  # "Karim Uddin, son of Abdul Jalil, holder of …"
    ("NAME", re.compile(rf"({_PERSON})[ \t]*,?[ \t]*(?=(?i:{_KIN}|holder of|holding|bearer of|bearing)\b)"), 1),
]
_SAYS = re.compile(r"[^\W_]")  # a letter or digit: a blank form line ("Name: ________") names nobody
_NAME_LABEL = re.compile(rf"(?i)\s*(?:{_NAME_EN}|(?:\S+\s+)?নাম|{_NAME_BN})\s*[:：ঃ]?\s*")  # "কর্মীর নাম", "পিতার নাম"
_LABEL = re.compile(rf"{_NAME_LABEL.pattern}|\s*(?:{_ADDR_EN}|{_ADDR_BN}|{_DOB}|{_ACCT}|{_PASS}|{_NID}|(?:{_CARD}|{_PHONE}){_NO}?)\s*[:：ঃ]?\s*")
_PERSON_CELL = re.compile(rf"{_PERSON}|{_PERSON_BN}")


def announces(label: str, value: str) -> bool:
    """In a table: whether `label` is a heading for something personal ("Name", "Passport No.") and `value` is that thing,
    not one more heading."""
    if not _LABEL.fullmatch(label) or _LABEL.fullmatch(value):
        return False
    if _NAME_LABEL.fullmatch(label):
        return bool(_PERSON_CELL.fullmatch(value.strip()))
    return sum(ch.isdigit() for ch in value) >= 4 or "," in value  # a number, a date, an address


@dataclass
class RedactionResult:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)  # placeholder -> original (never leaves the machine)
    redactions: list[Redaction] = field(default_factory=list)
    names: frozenset[str] = frozenset()  # full names, hidden wherever they stand (never leave the machine either)

    def receipt(self) -> PrivacyReceipt:
        counts: dict[str, int] = {}
        for r in self.redactions:
            counts[r.kind] = counts.get(r.kind, 0) + 1
        return PrivacyReceipt(redactions=self.redactions, counts=counts, redacted_text=self.text)


def _spans(text: str) -> list[tuple[int, int, str]]:
    norm = text.translate(BN_DIGITS)
    spans: list[tuple[int, int, str]] = []
    for kind, pat, grp in PATTERNS:
        for m in pat.finditer(norm):
            s, e = m.span(grp)
            value = norm[s:e].rstrip()
            e = s + len(value)
            if e - s < 2 or not _SAYS.search(PLACEHOLDER_RE.sub("", value)):
                continue
            spans.append((s, e, kind))
    # keep earliest, longest, non-overlapping spans
    spans.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    out: list[tuple[int, int, str]] = []
    last_end = -1
    for s, e, k in spans:
        if s >= last_end:
            out.append((s, e, k))
            last_end = e
    return out


def redact(text: str, mapping: dict[str, str] | None = None, names: frozenset[str] = frozenset()) -> RedactionResult:
    """Replace PII with stable placeholders like [PASSPORT_1]. A name read once beside its label is hidden everywhere;
    `names`: those of the whole document, when `text` is one clause of it. Nothing `find_pii` would stop is left: where
    two labels run into each other a second pass covers the rest, or the guard in the LLM layer would block every call of
    the job."""
    out = _cover(text, _spans(text), mapping)
    names |= _full_names(text, [v for ph, v in out.mapping.items() if ph.startswith("[NAME_") and ph not in (mapping or {})])
    if names:
        out = _cover_more(out, [(m.start(), m.end(), "NAME") for m in _anywhere(names).finditer(out.text)])
    for _ in range(3):
        if not (left := _spans(out.text)):
            break
        out = _cover_more(out, left)
    out.names = names
    return out


# "Company Name: Golden Star", "Job name: Machine Operator": hidden beside the label, but nobody to look for elsewhere
_NOT_A_PERSON = re.compile(
    r"(?i)(?:\b(?:company|firm|agency|organi[sz]ation|business|bank|branch|factory|project|job|post|position|trade|country)(?:'s)?[ \t]+name"
    rf"|(?:কোম্পানির|প্রতিষ্ঠানের|এজেন্সির|ব্যাংকের|শাখার|কারখানার|পদের|কাজের|দেশের)[ \t]+নাম){_SEP}$"
)
_TITLE = re.compile(rf"^(?:(?i:mr|mrs|ms|md|mst|mohammad|mohammed)\.?|{_TITLE_BN}|জনাব)\s+")


def _full_names(text: str, found: list[str]) -> frozenset[str]:
    """The full names among the values found in `text`: "Name: Karim Uddin" under the signature is also the KARIM UDDIN of
    the first line. One word alone could be any word of the contract, so it is left out."""
    full: set[str] = set()
    inside = [v[s:e] for v in found for s, e, kind in _spans(v) if kind == "NAME"]  # "Karim Uddin Father's Name: Abdul Jalil"
    for v in [*found, *inside]:
        at = [m.start() for m in re.finditer(re.escape(v), text)]
        # the whole value, or the name it starts with: "Karim Uddin Nationality: Bangladeshi", where a PDF ran two lines together
        name = _PERSON_CELL.fullmatch(v) or re.match(rf"{_PERSON}(?!\S)", v)
        if name and not any(_NOT_A_PERSON.search(text[max(0, i - 60) : i]) for i in at):
            full |= {n for n in (name.group(0), _TITLE.sub("", name.group(0))) if len(n.split()) > 1}
    return frozenset(full)


@lru_cache(maxsize=32)
def _anywhere(names: frozenset[str]) -> re.Pattern[str]:
    """Any of the names: no letter before it; after it a Bangla case ending may follow ("করিম উদ্দিনের"), an English
    letter not."""
    words = "|".join(r"\s+".join(map(re.escape, n.split())) for n in sorted(names, key=lambda n: (-len(n), n)))
    return re.compile(rf"(?<![\w\u0980-\u09ff])(?:{words})(?![A-Za-z])", re.I)


def _cover(text: str, spans: list[tuple[int, int, str]], mapping: dict[str, str] | None = None) -> RedactionResult:
    mapping = dict(mapping or {})
    reverse = {v: k for k, v in mapping.items()}
    counters: dict[str, int] = {}
    for ph in mapping:
        kind, n = ph.strip("[]").rsplit("_", 1)
        counters[kind] = max(counters.get(kind, 0), int(n))
    result: list[str] = []
    redactions: list[Redaction] = []
    pos = 0
    for s, e, kind in spans:
        original = text[s:e].strip()
        if original in reverse:
            ph = reverse[original]
        else:
            counters[kind] = counters.get(kind, 0) + 1
            ph = f"[{kind}_{counters[kind]}]"
            mapping[ph] = original
            reverse[original] = ph
        result.append(text[pos:s])
        result.append(ph)
        redactions.append(Redaction(placeholder=ph, kind=kind))
        pos = e
    result.append(text[pos:])
    return RedactionResult(text="".join(result), mapping=mapping, redactions=redactions)


def _cover_more(out: RedactionResult, spans: list[tuple[int, int, str]]) -> RedactionResult:
    more = _cover(out.text, spans, out.mapping)
    return RedactionResult(text=more.text, mapping=more.mapping, redactions=[*out.redactions, *more.redactions])


def find_pii(text: str) -> list[tuple[str, str]]:
    """Return (kind, value) for every identifier still present. Empty list means clean."""
    return [(k, text[s:e]) for s, e, k in _spans(text)]


def rehydrate(text: str, mapping: dict[str, str]) -> str:
    """Restore placeholders locally (only for documents rendered on the user's own device)."""
    for _ in range(4):  # a value found on a later pass can hold placeholders of its own
        text = PLACEHOLDER_RE.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)
    return text
