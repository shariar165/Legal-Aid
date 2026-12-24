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


_THREE = {c.currency for c in countries.load_countries() if c.currency_decimals == 3}
_THREE_DECIMALS = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})*|\d+)\.(\d{3})(?!\d|[.,]\d)")


def plain(text: str, country: Country | None = None) -> str:
    """Contract text for a model, with money in rials and dinars written so that it cannot be misread. They have three decimals,
    and a model read "RO 20.000" as twenty thousand: "RO 20.000" -> "RO 20", "KD 90.500" -> "KD 90.50", "BD 8.275" ->
    "BD 8.2750". The value never changes, and the reader still sees the contract's own figures. In a contract for such a
    country a bare figure counts too ("Basic salary (RO): 90.000"), unless it is money of another country."""
    if not _THREE_DECIMALS.search(text):
        return text
    money = money_in(text, country)
    ours = [m for m in money if m.currency in _THREE]
    others = [m for m in money if m.currency not in _THREE]
    everywhere = country is not None and country.currency in _THREE

    def write(m: re.Match[str]) -> str:
        def within(found: list[Money]) -> bool:
            return any(a.start <= m.start() < a.end for a in found)

        whole, part = m.groups()
        if int(whole.replace(",", "")) == 0 or within(others) or not (everywhere or within(ours)):
            return m.group(0)  # "0.600" is clear as it is
        if int(part) == 0:
            return whole
        return f"{whole}.{part[:2]}" if int(part[2]) == 0 else f"{whole}.{part}{'০' if part[2] > '9' else '0'}"

    return _THREE_DECIMALS.sub(write, text)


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
CUT = r"deduct|\bwithh[eo]ld|\brecover|\bbe cut\b|\bcut from\b|\bset[- ]?off\b|\bless\b(?!\s+than)|\bminus\b|কর্তন|কাটা|কেটে"
# what the worker owes or pays: a deduction when the sentence cuts it from the pay, never the salary itself
OWED = (r"\bpenalt|\bfines?\b|\bdamages\b|\bcompensation\b|\bfees?\b|\bcosts?\b|\bcharges?\b|\blevy\b|\bbonds?\b|\bdeposit"
        r"|\badvances?\b|\bloans?\b|\binsurance\b|\bticket|জরিমানা|ফি(?![\u0980-\u09ff])|খরচ|জামানত|ঋণ")
EXTRA = (r"\bovertime\b|\ballowances?\b|\bbonus|\bgratuity\b|\baward\b|\brefund|ওভারটাইম|ভাতা|বোনাস"  # on top of the salary
         r"|\bleft with\b|\btake[- ]home\b|\bin hand\b")  # or what is left of it
_PAY, _CUT, _EXTRA = (re.compile(p, re.I) for p in (PAY, CUT, EXTRA))
_WORD = re.compile(rf"(?P<pay>{PAY})|(?P<cut>{CUT})|(?P<owed>{OWED})|(?P<extra>{EXTRA})", re.I)
# "salary, excluding overtime and allowances, of RM 1,200": the words left out say nothing about the amount
_LEFT_OUT = re.compile(r"\b(?:excluding|exclusive of|not including|before|without|plus)\b[^,;)।]*[,;)।]?", re.I)
# "deduct from the Worker's salary RM 300", "10% of the salary and RM 20": that salary is where the money comes from, not what
# the amount is. The salary's own figure still follows it directly: "deduct RM 300 from the salary of RM 1,200"
_FROM_PAY = re.compile(rf"(?P<cut>{CUT})(?P<mid>[^.;।]{{0,60}}?)\b(?:from|out of|against)\s+(?:[^\W\d][\w'’]*\s+){{0,4}}?(?:{PAY})"
                       rf"(?!\s*(?:of|is|being|\()\s*$)|(?:বেতন|মজুরি|পারিশ্রমিক)\S*\s+(?:থেকে|হতে)|%\s+of\s+(?:[^\W\d][\w'’]*\s+){{0,3}}?(?:{PAY})", re.I)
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
    for last in _WORD.finditer(_FROM_PAY.sub(r"\g<cut>\g<mid>", _LEFT_OUT.sub(" ", text[: m.start]))):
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

_ITEMS = re.compile(r"\n\s*\((?:[a-z]|i{2,3}|iv)\)\s*|;\s*(?:and\s+)?\((?:[a-z]|i{2,3}|iv)\)\s*")
_SENTENCE = re.compile(r"(?<=[;।])\s+|(?<=[^\W\d]{2}\.)\s+(?=[^\Wa-z\d])|\n\s*\n")
_NOT_CUT = re.compile(r"\b(?:not|never|no)\b(?![^.;।]*\b(?:except|other than|save)\b)[^.;,।]{0,30}(?:deduct|withh[eo]ld|recover|be cut)"
                      r"|(?:কর্তন|কাটা|কেটে)[^।;,]{0,25}(?:হবে|যাবে|পারবে)\s*না", re.I)

_month, _monthly, _month_bn, _monthly_bn = _UNITS["month"]
_EVERY_MONTH = re.compile(rf"\b(?:per|each|every)\s+(?:{_month})|\b(?:{_monthly})|প্রতি\s*{_month_bn}\S*|{_monthly_bn}|{_month_bn}ে(?!\S)", re.I)
# a month that says nothing about the cutting: pay day ("the 7th of each month"), "26 days per month", "the monthly basic salary"
_OTHER_MONTH_BEFORE = re.compile(r"\b(?:of|days?|hours?|times)\s+$", re.I)
_OTHER_MONTH_AFTER = re.compile(rf"^\s+(?:(?:basic|gross|net|fixed|total|মূল|মোট)\s+){{0,2}}(?:{PAY})", re.I)
# "… the wages every month and may deduct RM 500": the month stays with the first verb
_NEXT_VERB = re.compile(r"\b(?:and|but|or|if|when|unless)\s+(?:\w+\s+){0,3}?"
                        r"(?:shall|will|may|must|can|is|are|be|pays?|receives?|deducts?|withholds?|recovers?)\b", re.I)
_ONCE = re.compile(r"\b(?:first|last|final|next)\s+(?:month|salary|wages?|pay|settlement)|\bone[- ]time\b|\bonce\b|\blump sum\b|\bon arrival\b"
                   r"|\binstal?ments?\b|এককালীন|কিস্তি", re.I)
# "to recover the visa and medical expenses of RM 2,400", "for the levy of RM 1,200": the whole debt, not a month's cut
_DEBT = re.compile(rf"\b(?:recover\w*|repay\w*|cover|settle|clear|towards?|for|against)\b[^;()]{{0,100}}?(?:{OWED}|\bexpenses?\b|\bdebts?\b)\s+of\s*$", re.I)
_GIVEN = re.compile(r"\b(?:pays?|paid|receives?|earns?|gets?)\b[^.;।]{0,60}$", re.I)
_TOTAL = re.compile(r"\btotal\b|\baltogether\b|মোট", re.I)

_DURATION = r"\b(?:for|over|during)\s+(?:a\s+period\s+of\s+|the\s+first\s+)?(?:[a-z-]+\s+)?\(?(\d{1,3})\)?\s+(?:calendar\s+)?months?\b"
_MONTHS = re.compile(rf"{_DURATION}|(\d{{1,3}})\s*মাস\s+(?:ধরে|পর্যন্ত|যাবৎ|যাবত)", re.I)
# words beside an amount that do not say what it is for: when, for how long, out of what, "will be deducted", "a sum of"
_BESIDE = re.compile(rf"{_periods(False)}|{_DURATION}|\b(?:from|out of|against)\s+(?:[^\W\d][\w'’]*\s+){{0,4}}?(?:{PAY})"
                     r"|(?:\S+\s+){0,2}?(?:বেতন|মজুরি|পারিশ্রমিক)\S*\s+(?:থেকে|হতে)"
                     r"|\b(?:shall|will|may|can|must|is|are)\s+(?:be\s+)?(?:deducted|withheld|recovered|cut)\b|\b(?:an?|the)\s+(?:sum|amount)\s+of\b", re.I)
_FOR = re.compile(r"^[^.;।]{0,30}?\b(?:for|as|against|towards?|on account of|in respect of)\s+(?:(?:the|his|her|their)\s+)?"
                  r"([^\W\d][^,;.।()\d]{2,60}?)(?=\s+and\s*$|\s+(?:for|from|at|per|every|each)\b|\s*(?:[,;.।()\d]|$))", re.I)
_TO_RECOVER = re.compile(r"^[^.;।]{0,30}?\bto (?:recover|repay|cover)\s+(?:(?:the|his|her|their)\s+)?([^\W\d][^;.।()\d]{2,80}?)(?=\s+of\s*$|\s*(?:[;.।()\d]|$))", re.I)
_FOR_BN = re.compile(r"((?:[^\s\d.।]+\s+){0,2}[^\s\d.।]+)\s+বাবদ")
_CUT_LEAD = re.compile(r"^.*?(?:\bdeduct\w*|\bwithh[eo]ld\w*|\brecover\w*)\s*(?:of\s+|for\s+)?", re.I | re.S)


def _by_month(text: str, found: list[Money], cut: bool) -> bool:
    """The words beside no amount say "every month". In a sentence (`cut`) they have to say it of the cutting: "every month the
    Employer shall deduct …", "… is deducted from the salary monthly"; a list item has only its own words."""
    taken = [(m.end, m.end + p.end()) for m in found if (p := _PERIOD_AFTER.search(text[m.end :]))]
    for w in _EVERY_MONTH.finditer(text):
        if (any(a <= w.start() < b for a, b in taken) or _OTHER_MONTH_BEFORE.search(text[: w.start()])
                or _OTHER_MONTH_AFTER.search(text[w.end() :])):
            continue
        between = [text[min(w.end(), c.start()) : max(c.end(), w.start())] for c in _CUT.finditer(text)]
        if not cut or any(not _NEXT_VERB.search(b) for b in between):
            return True
    return False


def _what_for(before: str, after: str) -> str:
    """What a deduction is for, from the words around its amount: "accommodation" in "RM 300 per month for accommodation"."""
    before, after = _BESIDE.sub(" ", before), _BESIDE.sub(" ", after)
    if named := [n for p in (_FOR, _TO_RECOVER) if (n := p.search(after))]:
        return re.sub(r"\s+of$", "", min(named, key=lambda n: n.start(1)).group(1).strip())
    for words in (before, after):
        if n := _FOR_BN.search(re.sub(r"^\s*(?:[\d.]+[.)।]|ও|এবং|আর)\s+", "", words)):
            return n.group(1).strip()
    name = re.split(r"[:;,]|\((?:[a-z]|i{2,3}|iv)\)", _CUT_LEAD.sub("", before).strip(" ;.,:"))[-1]
    name = re.sub(r"\s*\b(?:of|at|is)\s*$", "", re.sub(r"^\s*(?:(?:[\d.]+[.)।]?|the|an?|and|also)(?:\s+|$))+", "", name, flags=re.I), flags=re.I).strip()
    if name and not re.search(r"\b(?:shall|will|may|must|can|is|are)\b", name, re.I):
        return name
    return "কর্তন" if re.search("কর্তন|কাটা|কেটে", before + after) else "deduction"


def _cuts(text: str, country: Country | None, monthly: bool, item: bool) -> list[tuple[Money, str, str]]:
    """The amounts a sentence or a list item takes from the pay every month, each with its own words before and after it.
    `monthly`: the sentence, or the sentence before the list, says "every month" for all of them."""
    out, start = [], 0
    for m, stop in _with_stops(money_in(text, country), len(text)):
        before, after = text[start : m.start], text[m.end : stop]
        period = _PERIOD_AFTER.search(after)
        start = m.end + (period.end() if period else 0)
        what = _is(text, m, stop)
        if period:
            every = bool(period.group("month"))
        else:
            other = _PERIOD_BEFORE.search(before)
            every = (monthly and not (other and not other.group("month")) and not _ONCE.search(f"{before} | {after}") and not _DEBT.search(before)
                     and (item or what is not None or not _GIVEN.search(before)))
        if every and what not in ("pay", "extra"):
            out.append((m, before, after))
    return out


def deductions(clauses: list[Clause], country: Country | None = None, paid_in: str | None = None) -> list[Deduction]:
    """The amounts cut from the pay every month. A lettered list gives one per item, named by the item's own words; in
    running text every monthly amount counts whose sentence cuts it from the pay. `paid_in`: the salary's currency. An
    amount in another one ("BDT 5,000 a month" from a salary in RM) cannot be subtracted, so it is left out. A total
    counts only when the parts are not given."""
    out: list[tuple[Deduction, bool]] = []

    def add(m: Money, label: str, scope: str, total: bool) -> None:
        if paid_in and m.currency != paid_in:
            return
        months = _MONTHS.search(scope)
        out.append((Deduction(label=label[:90], amount=m.amount, per="month", months=int(months.group(1) or months.group(2)) if months else None), total))

    for c in clauses:
        text = _nfc(c.text)
        if not _CUT.search(text):
            continue
        intro, *items = _ITEMS.split(text)
        listed = bool(items) and bool(_CUT.search(intro)) and not _NOT_CUT.search(intro)
        monthly = in_list = False  # "deduct from the wages: hostel RM 200 per month; food RM 150 per month": what follows ";" is cut too
        for sentence in _SENTENCE.split(intro if listed else text):
            own = bool(_CUT.search(sentence))
            if _NOT_CUT.search(sentence) or not (own or in_list):
                in_list = False
                continue
            found = money_in(sentence, country)
            if own:
                monthly = _by_month(sentence, found, True)
                in_list = bool(found) and ":" in sentence[: found[0].start]
            for m, before, after in _cuts(sentence, country, monthly, not own):
                add(m, _what_for(before, after), after, bool(_TOTAL.search(before)))
            in_list = in_list and sentence.rstrip().endswith(";")
        for item in (i.strip() for i in items if listed):
            found = money_in(item, country)
            monthly = _by_month(intro, money_in(intro, country), True) or _by_month(item, found, False)
            if cuts := _cuts(item, country, monthly, True):
                m, before, after = cuts[0]
                name = re.sub(r"(?:\s+(?:of|at|deducted)|,)\s*$", "", item[: found[0].start].strip()).strip(" ;.,")
                add(m, name or _what_for(before, after), item, bool(_TOTAL.search(before)))
    parts = [d for d, total in out if not total]
    return parts or [d for d, _ in out]
