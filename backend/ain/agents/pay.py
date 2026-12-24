"""What a contract says about pay (ingestion): the monthly salary, and what is cut from it each month.

Plain patterns, no model. An amount is read by the words around it, so an overtime rate, a penalty or a deduction that
stands in the salary clause is never taken for the salary, and pay by the hour is never compared with a monthly
minimum. Where nothing says what an amount is, it is left out: the Router's model may still fill the gap.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice

from ain import countries
from ain.countries import Country
from ain.models import Clause, Deduction


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


# ------------------------------------------------------------------ amounts

# Destination countries and their currencies come from the registry (ain/countries.yaml).
CURRENCY = {"bdt": "BDT", "tk": "BDT", "taka": "BDT", "টাকা": "BDT", "৳": "BDT", "usd": "USD", "us$": "USD", "$": "USD",
            **{_nfc(k): v for k, v in countries.currency_codes().items()}}
_CUR = "|".join(re.escape(k) for k in sorted(CURRENCY, key=len, reverse=True))
_AMOUNT = r"\d(?:[\d,]{0,15}\d)?(?:\.\d+)?"
MAX_AMOUNTS = 60  # in one clause: more is a table of figures, not a pay clause


@dataclass(frozen=True)
class Money:
    amount: float
    currency: str
    text: str
    start: int
    end: int


def _signs(country: Country | None) -> tuple[str, ...]:
    return tuple(sorted((_nfc(s) for s in country.currency_signs), key=len, reverse=True)) if country else ()


@lru_cache
def _money_re(signs: tuple[str, ...]) -> re.Pattern[str]:
    """"RM 1,200", "(1,200) riyals" or "১২,৫০০/- (বারো হাজার পাঁচশত) টাকা"; the lookarounds keep "rm" in "form 3" or "kd"
    in "kd5" from counting. `signs`: the destination's own ("SR", "$"), tried first; a capital one matches only as written."""
    own = "".join(f"{re.escape(s) if s.islower() else f'(?-i:{re.escape(s)})'}|" for s in signs)
    cur = own + _CUR
    return re.compile(rf"(?<![A-Za-z])({cur})\.?\s?({_AMOUNT})"
                      rf"|(?<![\d,.])({_AMOUNT})\)?(?:/[-=])?\s?(?:\([^()]{{0,80}}\)\s?)?({cur})s?(?![A-Za-z]|\.?\s?\d)", re.I)


def currency(name: str, country: Country | None = None) -> str:
    """The code facts use for a currency as a contract writes it: "SR" -> SAR in a Saudi contract, "MYR" -> RM."""
    name = _nfc(name.strip())
    if country and {name, name.lower()} & set(_signs(country)):
        return country.currency
    return CURRENCY.get(name.lower().rstrip("."), name.upper())


def money_in(text: str, country: Country | None = None) -> list[Money]:
    """The amounts of money in `text` (NFC), in order."""
    out = []
    for m in islice(_money_re(_signs(country)).finditer(text), MAX_AMOUNTS):
        cur, amount = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        out.append(Money(float(amount.replace(",", "")), currency(cur, country), m.group(0), m.start(), m.end()))
    return out


def _with_stops(found: list[Money], end: int) -> list[tuple[Money, int]]:
    """Each amount with where its own words stop: at the next amount, or at the end of the text."""
    return list(zip(found, [m.start for m in found[1:]] + [end]))


# ------------------------------------------------------------------ the period an amount is paid for

_UNITS = {
    "month": (r"(?:calendar\s+)?month\b|mth\b", r"monthly\b|p\.\s?m\.|p/m\b", "মাস", "মাসিক"),
    "hour": (r"hour\b|hr\b", r"hourly\b", "ঘ(?:ণ্|ন্)টা", "ঘ(?:ণ্|ন্)টাপ্রতি"),
    "day": (r"(?:working\s+)?day\b|diem\b", r"daily\b", "দিন", "দৈনিক"),
    "week": (r"week\b", r"weekly\b", "সপ্তাহ", "সাপ্তাহিক"),
    "year": (r"year\b|annum\b", r"yearly\b|annual(?:ly)?\b|p\.\s?a\.", "বছর", "বার্ষিক"),
}


def _periods(named: bool) -> str:
    """"per month", "a day", "/hour", "monthly", "প্রতি মাসে", "মাসিক"; `named`: one group for each unit."""
    return "|".join(
        (f"(?P<{unit}>" if named else "(?:")
        + rf"(?:(?:per|an?|each|every)\s+|/\s?)(?:{noun})|\b(?:{adverb})|প্রতি\s*{bn}\S*|{bn_adverb}|{bn}ে(?!\S))"
        for unit, (noun, adverb, bn, bn_adverb) in _UNITS.items()
    )


_PERIOD_AFTER = re.compile(rf"^\s*(?:/[-=]\s*)?(?:only\s*)?(?:\([^()]{{0,80}}\)\s*)?,?\s*(?:{_periods(True)})", re.I)
_PERIOD_BEFORE = re.compile(rf"(?:{_periods(True)})\s*(?P<between>(?:[^\s\d]+\s+){{0,4}})$", re.I)


def _period(text: str, start: int, end: int) -> tuple[str | None, str]:
    """The period an amount is paid for, and the words between it and the amount: "RM 65 per day" -> ("day", ""),
    "monthly gross wage of BDT 12,500" -> ("month", "gross wage of "). (None, "") when the contract names none."""
    if m := _PERIOD_AFTER.search(text[end:]):
        return next(u for u in _UNITS if m.group(u)), ""
    if m := _PERIOD_BEFORE.search(text[:start]):
        return next(u for u in _UNITS if m.group(u)), m.group("between")
    return None, ""


def period_of(text: str, amount: float, country: Country | None = None) -> str:
    """The period of an amount a model read, from the words beside that number in the document: "month" unless the
    document says otherwise there."""
    text = _nfc(text)
    spots = [(m.start, m.end) for m in money_in(text, country) if m.amount == amount]
    spots += [m.span() for m in re.finditer(_AMOUNT, text) if float(m.group(0).replace(",", "")) == amount]
    return next((p for start, end in spots if (p := _period(text, start, end)[0])), "month")


# ------------------------------------------------------------------ what an amount is

# "unpaid wages" say nothing about what the wage is
PAY = (r"\bsalar(?:y|ies)\b|\b(?<!unpaid )(?<!outstanding )wages?\b|\bremuneration\b|\b(?:basic|gross|net|monthly) pay\b"
       r"|বেতন|মজুরি|পারিশ্রমিক")
CUT = r"deduct|\bwithh[eo]ld|\brecover|\bset[- ]?off\b|\bless\b(?!\s+than)|\bminus\b|কর্তন|কাটা|কেটে"
# what the worker owes or pays: a deduction when the sentence cuts it from the pay, never the salary itself
OWED = (r"\bpenalt|\bfines?\b|\bdamages\b|\bcompensation\b|\bfees?\b|\bcosts?\b|\bcharges?\b|\blevy\b|\bbonds?\b|\bdeposit"
        r"|\badvances?\b|\bloans?\b|\binsurance\b|\bticket|জরিমানা|ফি(?![\u0980-\u09ff])|খরচ|জামানত|ঋণ")
EXTRA = r"\bovertime\b|\ballowances?\b|\bbonus|\bgratuity\b|\baward\b|\brefund|ওভারটাইম|ভাতা|বোনাস"  # on top of the salary
_PAY, _CUT, _EXTRA = (re.compile(p, re.I) for p in (PAY, CUT, EXTRA))
_WORD = re.compile(rf"(?P<pay>{PAY})|(?P<cut>{CUT})|(?P<owed>{OWED})|(?P<extra>{EXTRA})", re.I)
# "salary, excluding overtime and allowances, of RM 1,200": the words left out say nothing about the amount
_LEFT_OUT = re.compile(r"\b(?:excluding|exclusive of|not including|before|without|plus)\b[^,;)।]*[,;)।]?", re.I)
_CUT_AFTER = re.compile(r"^[^,;।]{0,60}?\b(?:is|are|be)\s+(?:deducted|withheld|recovered|cut)\b"
                        r"|^[^,;।]{0,40}?(?:কর্তন|কাটা|কেটে)", re.I)
# "RM 5,000 penalty", on one line: in a table the next line's "Housing allowance" names the next amount
_NAMED_AFTER = re.compile(r"^[ \t]*(?:as\s+)?(?:an?\s+|the\s+)?"
                          r"(?:(?!excluding|exclusive|including|plus|and|with|without|less|per)[^\W\d]+\s+)?"
                          rf"(?:{OWED}|{EXTRA})", re.I)
# "RM 1,200 per month as basic salary", never "RM 5,000 and loses his wages"
_PAY_AFTER = re.compile(rf"^\s*(?:(?:{_periods(False)})\s*)?(?:(?:as|in|for|of)\s+)?"
                        rf"(?:(?:his|her|the|an?|basic|gross|net|monthly|fixed)\s+)*(?:{PAY})", re.I)


def _is(text: str, m: Money, stop: int) -> str | None:
    """What an amount is: "pay", "cut", "owed" or "extra"; None when no word says. The words right after it count first
    ("RM 5,000 penalty"), then the nearest word before it in the clause. `stop`: where the next amount starts."""
    after = text[m.end : stop]
    if _CUT_AFTER.search(after):
        return "cut"
    if n := _NAMED_AFTER.search(after):
        return "extra" if _EXTRA.search(n.group(0)) else "owed"
    last = None
    for last in _WORD.finditer(_LEFT_OUT.sub(" ", text[: m.start])):
        pass
    if last:
        return last.lastgroup
    return "pay" if _PAY_AFTER.search(after) else None


# ------------------------------------------------------------------ the salary


@dataclass(frozen=True)
class Salary:
    money: Money
    clause_id: str
    period: str = "month"


# "The Employer shall pay the Worker RM 1,200 per month", with no word for salary in the clause
_PAID = re.compile(r"\b(?:be\s+paid|receives?|earns?|pays?\s+(?:to\s+)?(?:the\s+)?(?:worker|employee|second\s+party|him|her|you))\b"
                   r"[^.;।]{0,60}$", re.I)


def salary(clauses: list[Clause], country: Country | None = None) -> Salary | None:
    """The first amount the contract calls the salary or wage, by the month or with no period named. Pay by the hour, day,
    week or year is returned only when that is all there is."""
    unnamed: Salary | None = None
    other: Salary | None = None
    for c in clauses:
        text = _nfc(c.text)
        for m, stop in _with_stops(money_in(text, country), len(text)):
            what, (period, _) = _is(text, m, stop), _period(text, m.start, m.end)
            if what == "pay" and period in (None, "month"):
                return Salary(m, c.id)
            if what == "pay":
                other = other or Salary(m, c.id, period)
            elif what is None and period == "month" and _PAID.search(text[: m.start]):
                unnamed = unnamed or Salary(m, c.id)
    return unnamed or other


# ------------------------------------------------------------------ monthly deductions

_ITEMS = re.compile(r"\n\s*\([a-z]\)\s*|;\s*\([a-z]\)\s*")
_SENTENCE = re.compile(r"(?<=[;।])\s+|(?<=[^\W\d]{2}\.)\s+(?=[^\Wa-z\d])|\n\s*\n")
_NOT_CUT = re.compile(r"\b(?:not|never|no)\b(?![^.;।]*\b(?:except|other than|save)\b)[^.;,।]{0,30}(?:deduct|withh[eo]ld|recover)"
                      r"|(?:কর্তন|কাটা|কেটে)[^।;,]{0,25}(?:হবে|যাবে|পারবে)\s*না", re.I)
_MONTHS = re.compile(r"for\s+(\d{1,3})\s+months", re.I)
_LABEL_AFTER = re.compile(r"^[^.;।]{0,30}?\b(?:for|as|towards?|on account of|in respect of)\s+(?:(?:the|his|her|their)\s+)?"
                          r"([^\W\d][^,;.।()\d]{2,60}?)(?=\s+and\s*$|\s+(?:for|from|at|per|every|each)\b|\s*(?:[,;.।()\d]|$))", re.I)
_LABEL_BN = re.compile(r"((?:[^\s\d.।]+\s+){0,2}[^\s\d.।]+)\s+বাবদ")
_CUT_LEAD = re.compile(r"^.*?(?:\bdeduct\w*|\bwithh[eo]ld\w*|\brecover\w*)\s*(?:of\s+|for\s+)?", re.I | re.S)


def _label(sentence: str, m: Money, stop: int) -> str:
    """What a deduction written in a sentence is for: "accommodation" in "deduct RM 300 per month for accommodation"."""
    if n := _LABEL_AFTER.search(sentence[m.end : stop]):
        return n.group(1).strip()
    before = sentence[: m.start]
    if n := _LABEL_BN.search(before):
        return n.group(1).strip()
    if n := _PERIOD_BEFORE.search(before):  # "প্রতি মাসে ৫,০০০ টাকা কর্তন" says when, not what for
        before = before[: n.start()]
    lead = re.sub(r"\s*(?:\bfrom\b.*|(?:\bof|\bat|:|,)\s*)$", "", _CUT_LEAD.sub("", before), flags=re.I | re.S)
    lead = re.sub(r"^(?:[\d.]+[.)।]\s*|the\s+|an?\s+|(?:বেতন|মজুরি)\s+(?:থেকে|হতে)\s*)+", "", lead.strip(" ;.,:"), flags=re.I)
    return lead or ("কর্তন" if re.search("কর্তন|কাটা|কেটে", sentence) else "deduction")


def deductions(clauses: list[Clause], country: Country | None = None, paid_in: str | None = None) -> list[Deduction]:
    """The amounts cut from the pay every month. A lettered list gives one per item, named by the item's own words; in
    running text every monthly amount counts whose sentence cuts it from the pay. `paid_in`: the salary's currency. An
    amount in another one ("BDT 5,000 a month" from a salary in RM) cannot be subtracted, so it is left out."""
    out: list[Deduction] = []

    def add(label: str, m: Money, scope: str) -> None:
        if paid_in and m.currency != paid_in:
            return
        months = _MONTHS.search(scope)
        out.append(Deduction(label=label[:90], amount=m.amount, per="month", months=int(months.group(1)) if months else None))

    for c in clauses:
        text = _nfc(c.text)
        if not _CUT.search(text):
            continue
        intro, *items = _ITEMS.split(text)
        listed = bool(items) and bool(_CUT.search(intro)) and not _NOT_CUT.search(intro)
        for item in (i.strip() for i in items if listed):
            found = money_in(item, country)
            hit = next((m for m, stop in _with_stops(found, len(item))
                        if _period(item, m.start, m.end)[0] == "month" and _is(item, m, stop) not in ("pay", "extra")), None)
            if hit:
                label = re.sub(r"(?:\s+(?:of|at|deducted)|,)\s*$", "", item[: found[0].start].strip()).strip(" ;.,") or item
                add(label, hit, item)
        for sentence in _SENTENCE.split(intro if listed else text):
            if not _CUT.search(sentence) or _NOT_CUT.search(sentence):
                continue
            for m, stop in _with_stops(money_in(sentence, country), len(sentence)):
                period, between = _period(sentence, m.start, m.end)
                # "from his monthly salary RM 3,000": the salary is monthly, not the amount
                if period == "month" and not _PAY.search(between) and _is(sentence, m, stop) not in ("pay", "extra"):
                    add(_label(sentence, m, stop), m, sentence[m.end : stop])
    return out
