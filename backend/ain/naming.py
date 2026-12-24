"""Human-readable names: bilingual citation labels built from corpus records (never typed by hand), and the contract's own
clause numbers in place of our internal ids."""

from __future__ import annotations

import re

from ain.models import AnalysisResult, Clause, L10n, Section

EN_TO_BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def amount(n: float) -> str:
    """Money as we print it: "1,200", and the fraction only when there is one ("90.50", "8.275")."""
    n = round(n, 3)
    return f"{n:,.0f}" if n == int(n) else f"{n:,.2f}" if round(n, 2) == n else f"{n:,.3f}"


BN_ACT_NAMES = {
    "BD-CONTRACT-1872": "চুক্তি আইন, ১৮৭২",
    "BD-STAMP-1899": "স্ট্যাম্প আইন, ১৮৯৯",
    "BD-FERA-1947": "বৈদেশিক মুদ্রা নিয়ন্ত্রণ আইন, ১৯৪৭",
    "BD-CPC-1908": "দেওয়ানী কার্যবিধি, ১৯০৮",
    "ILO-C029": "আইএলও কনভেনশন ২৯ (জবরদস্তিমূলক শ্রম)",
    "ILO-C095": "আইএলও কনভেনশন ৯৫ (মজুরি সুরক্ষা)",
    "ILO-C181": "আইএলও কনভেনশন ১৮১ (বেসরকারি নিয়োগ সংস্থা)",
    "ILO-P029": "আইএলও জবরদস্তিমূলক শ্রম প্রটোকল ২০১৪",
    "UN-ICRMW-1990": "জাতিসংঘ অভিবাসী শ্রমিক কনভেনশন ১৯৯০",
    "ILO-CEACR-C087-2023": "আইএলও বিশেষজ্ঞ কমিটির পর্যবেক্ষণ, কনভেনশন ৮৭ (বাংলাদেশ, ২০২৩)",
    "ILO-CEACR-C098-2023": "আইএলও বিশেষজ্ঞ কমিটির পর্যবেক্ষণ, কনভেনশন ৯৮ (বাংলাদেশ, ২০২৩)",
    "ILO-CEACR-C029-2021": "আইএলও বিশেষজ্ঞ কমিটির পর্যবেক্ষণ, কনভেনশন ২৯ (বাংলাদেশ, ২০২১)",
    "MY-EA-1955": "কর্মসংস্থান আইন ১৯৫৫ (মালয়েশিয়া)",
    "MY-MWO-2024": "ন্যূনতম মজুরি আদেশ ২০২৪ (মালয়েশিয়া)",
    "MY-PA-1966": "পাসপোর্ট আইন ১৯৬৬ (মালয়েশিয়া)",
    "SA-LABOR-2005": "সৌদি শ্রম আইন (২০২৫ পর্যন্ত সংশোধিত)",
    "SA-DOMESTIC-2024": "সৌদি গৃহকর্মী প্রবিধান (২০২৪)",
    "AE-LABOUR-2021": "আমিরাতের শ্রম সম্পর্ক ডিক্রি-আইন ৩৩/২০২১",
    "QA-LABOUR-2004": "কাতারের শ্রম আইন (আইন ১৪/২০০৪)",
    "OM-LABOUR-2023": "ওমানের শ্রম আইন (রাজকীয় ডিক্রি ৫৩/২০২৩)",
    "KW-LABOUR-2010": "কুয়েতের বেসরকারি খাত শ্রম আইন (আইন ৬/২০১০)",
    "MV-EA-2008": "মালদ্বীপের কর্মসংস্থান আইন (আইন ২/২০০৮)",
    "BH-LABOUR-2012": "বাহরাইনের বেসরকারি খাত শ্রম আইন (আইন ৩৬/২০১২)",
    "BH-LMRA-2006": "বাহরাইনের শ্রমবাজার নিয়ন্ত্রণ আইন (আইন ১৯/২০০৬)",
    "SG-EFMA-1990": "বিদেশি জনশক্তি নিয়োগ আইন ১৯৯০ (সিঙ্গাপুর)",
    "SG-EA-1968": "কর্মসংস্থান আইন ১৯৬৮ (সিঙ্গাপুর)",
    "SG-PA-2007": "পাসপোর্ট আইন ২০০৭ (সিঙ্গাপুর)",
    "STD-ILO-FAIR-2019": "আইএলও ন্যায্য নিয়োগ নীতিমালা ২০১৯",
    "STD-EPP": "এমপ্লয়ার পেস নীতি: চাকরির খরচ মালিকের",
    "STD-RBA-2024": "আরবিএ আচরণবিধি ৮.০",
    "EU-CSDDD-2024": "ইইউ করপোরেট টেকসই যথাযথ-পরিশ্রম নির্দেশনা ২০২৪/১৭৬০",
    "EU-GDPR-2016": "ইইউ সাধারণ উপাত্ত সুরক্ষা প্রবিধান (GDPR)",
    "BD-GFET-2018": "বাংলাদেশ ব্যাংক বৈদেশিক মুদ্রা লেনদেন নির্দেশিকা ২০১৮",
    "BD-FENOTIF-1977": "বাংলাদেশ ব্যাংক প্রজ্ঞাপন FE 1/77-BB",
    "BD-FECIRC-2020-13": "বাংলাদেশ ব্যাংক এফই সার্কুলার ১৩/২০২০",
}

SHORT_EN = {
    "BD-LABOUR-2006": "Bangladesh Labour Act 2006",
    "BD-EPZLABOUR-2019": "Bangladesh EPZ Labour Act 2019",
    "BD-OEMA-2013": "Overseas Employment and Migrants Act 2013",
    "BD-TRAFFICKING-2026": "Human Trafficking and Migrant Smuggling Act 2026",
    "BD-TRAFFICKING-2012": "Human Trafficking Act 2012",
    "BD-PDP-2026": "Personal Data Protection Act 2026",
    "MY-EA-1955": "Employment Act 1955 (Malaysia)",
    "MY-MWO-2024": "Minimum Wages Order 2024 (Malaysia)",
    "MY-PA-1966": "Passports Act 1966 (Malaysia)",
    "SA-LABOR-2005": "Saudi Labor Law (as amended 2025)",  # ids keep 2005; the text is today's (spec 33 step 1.1)
    "SA-DOMESTIC-2024": "Saudi Domestic Workers Regulation (2024)",  # spec 33 step 1.2
    "AE-LABOUR-2021": "UAE Labour Relations Decree-Law 33/2021",
    "QA-LABOUR-2004": "Qatar Labour Law 14/2004",
    "OM-LABOUR-2023": "Oman Labour Law 53/2023",
    "KW-LABOUR-2010": "Kuwait Labour Law 6/2010",
    "MV-EA-2008": "Maldives Employment Act 2/2008",  # spec 33 step 2.1
    "BH-LABOUR-2012": "Bahrain Labour Law 36/2012",
    "BH-LMRA-2006": "Bahrain Labour Market Law 19/2006",
    "SG-EFMA-1990": "Employment of Foreign Manpower Act 1990 (Singapore)",
    "SG-EA-1968": "Employment Act 1968 (Singapore)",
    "SG-PA-2007": "Passports Act 2007 (Singapore)",
    "STD-ILO-FAIR-2019": "ILO Fair Recruitment Principles 2019",
    "STD-EPP": "Employer Pays Principle",
    "STD-RBA-2024": "RBA Code of Conduct 8.0",
    "EU-CSDDD-2024": "EU CSDDD 2024/1760",
    "EU-GDPR-2016": "EU GDPR",
    "BD-GFET-2018": "Bangladesh Bank GFET 2018",
    "BD-FENOTIF-1977": "Bangladesh Bank Notification FE 1/77-BB",
    "BD-FECIRC-2020-13": "Bangladesh Bank FE Circular 13/2020",
    "ILO-C029": "ILO Convention 29",
    "ILO-C095": "ILO Convention 95",
    "ILO-C181": "ILO Convention 181",
    "ILO-P029": "ILO Forced Labour Protocol 2014",
    "UN-ICRMW-1990": "UN Migrant Workers Convention 1990",
    "ILO-CEACR-C087-2023": "ILO CEACR observation on C87 (Bangladesh, 2023)",
    "ILO-CEACR-C098-2023": "ILO CEACR observation on C98 (Bangladesh, 2023)",
    "ILO-CEACR-C029-2021": "ILO CEACR observation on C29 (Bangladesh, 2021)",
}


def _unit(sec: Section) -> tuple[str, str]:
    if sec.kind == "company_policy":
        return "clause", "অনুচ্ছেদ"
    if sec.kind == "supervisory":  # an observation is cited by its topic, not by a number
        return "", ""
    if sec.act_key == "STD-EPP":  # a single statement, no numbered parts
        return "", ""
    if sec.act_key.startswith("STD-ILO-FAIR"):
        return "principle", "নীতি"
    if sec.act_key.startswith("STD-RBA"):
        return "§", "অংশ"
    if sec.act_key.startswith(("ILO-", "EU-", "SA-", "AE-", "QA-", "OM-", "KW-", "BH-")):  # Gulf laws number articles
        return "Art.", "অনুচ্ছেদ"
    if sec.act_key.startswith(("BD-GFET", "BD-FENOTIF", "BD-FECIRC", "MY-MWO")):
        return "para", "অনুচ্ছেদ"
    return "s.", "ধারা"


def label(sec: Section) -> L10n:
    en_act = SHORT_EN.get(sec.act_key, re.sub(r"^The\s+", "", sec.act_en).replace(",", ""))
    bn_act = BN_ACT_NAMES.get(sec.act_key, sec.act.replace(",", "") if sec.lang == "bn" else en_act)
    if sec.kind == "company_policy" and sec.jurisdiction == "COMPANY":  # a company's own published policy
        company = sec.act_en.split(": ", 1)[0]
        en_act, bn_act = f"{company} · published policy", f"{company} · প্রকাশিত নীতি"
    elif sec.kind == "company_policy":  # "Employer policy: handbook.pdf" / "কোম্পানির নীতি: handbook.pdf"
        bn_act = "কোম্পানির নীতি: " + sec.act_en.split(": ", 1)[-1]
    if sec.kind == "standard":  # never let a voluntary code read like a statute
        en_act, bn_act = f"{en_act} (voluntary standard)", f"{bn_act} (স্বেচ্ছামূলক মান, আইন নয়)"
    if sec.kind == "supervisory":  # nor an ILO supervisory comment like a court ruling or a statute
        en_act, bn_act = f"{en_act} · {sec.heading} (ILO supervisory, interpretive)", f"{bn_act} · {sec.heading} (আইএলও পর্যবেক্ষণ, ব্যাখ্যামূলক, আইন নয়)"
    part = _section_part(sec)
    if not part:
        return L10n(en=en_act, bn=bn_act)
    return L10n(en=f"{en_act} · {part[0]}", bn=f"{bn_act} · {part[1]}")


def _section_part(sec: Section) -> tuple[str, str] | None:
    """"s.31" / "ধারা ৩১": the unit and number from the corpus record, or None for a source cited without one."""
    u_en, u_bn = _unit(sec)
    if not u_en:
        return None
    section_bn = sec.section.replace("Ch.8 para 13", "অধ্যায় ৮ অনুচ্ছেদ ১৩").translate(EN_TO_BN_DIGITS)
    sec_en = sec.section if sec.section.startswith("Ch.") else f"{u_en} {sec.section}".replace("s. ", "s.")
    sec_bn = section_bn if sec.section.startswith("Ch.") else f"{u_bn} {section_bn}"
    return sec_en, sec_bn


# The Case Desk's law cell (spec 29 step 3.1): a name short enough for a narrow cell. Act names only; the section
# number always comes from the corpus record (`_section_part`).
SHORT_ACT = {
    "BD-LABOUR-2006": ("Labour Act 2006", "শ্রম আইন ২০০৬"),
    "BD-EPZLABOUR-2019": ("EPZ Labour Act 2019", "ইপিজেড শ্রম আইন ২০১৯"),
    "BD-OEMA-2013": ("OEMA 2013", "অভিবাসী আইন ২০১৩"),
    "BD-TRAFFICKING-2026": ("Trafficking Act 2026", "মানবপাচার আইন ২০২৬"),
    "BD-TRAFFICKING-2012": ("Trafficking Act 2012", "মানবপাচার আইন ২০১২"),
    "BD-PDP-2026": ("PDP Act 2026", "উপাত্ত সুরক্ষা আইন ২০২৬"),
    "BD-CONTRACT-1872": ("Contract Act 1872", "চুক্তি আইন ১৮৭২"),
    "BD-STAMP-1899": ("Stamp Act 1899", "স্ট্যাম্প আইন ১৮৯৯"),
    "BD-FERA-1947": ("FERA 1947", "বৈদেশিক মুদ্রা আইন ১৯৪৭"),
    "BD-CPC-1908": ("CPC 1908", "দেওয়ানী কার্যবিধি ১৯০৮"),
    "BD-GFET-2018": ("GFET 2018", "জিএফইটি ২০১৮"),
    "BD-FENOTIF-1977": ("FE 1/77-BB", "এফই ১/৭৭-বিবি"),
    "BD-FECIRC-2020-13": ("FE Circular 13/2020", "এফই সার্কুলার ১৩/২০২০"),
    "MY-EA-1955": ("Employment Act 1955 (MY)", "কর্মসংস্থান আইন ১৯৫৫ (মালয়েশিয়া)"),
    "MY-MWO-2024": ("Minimum Wages Order 2024 (MY)", "ন্যূনতম মজুরি আদেশ ২০২৪ (মালয়েশিয়া)"),
    "MY-PA-1966": ("Passports Act 1966 (MY)", "পাসপোর্ট আইন ১৯৬৬ (মালয়েশিয়া)"),
    "SA-LABOR-2005": ("Saudi Labor Law (as amended 2025)", "সৌদি শ্রম আইন (২০২৫ পর্যন্ত সংশোধিত)"),
    "SA-DOMESTIC-2024": ("Saudi Domestic Workers Regulation (2024)", "সৌদি গৃহকর্মী প্রবিধান (২০২৪)"),
    "AE-LABOUR-2021": ("UAE Labour Law 2021", "আমিরাত শ্রম আইন ২০২১"),
    "QA-LABOUR-2004": ("Qatar Labour Law 2004", "কাতার শ্রম আইন ২০০৪"),
    "OM-LABOUR-2023": ("Oman Labour Law 2023", "ওমান শ্রম আইন ২০২৩"),
    "KW-LABOUR-2010": ("Kuwait Labour Law 2010", "কুয়েত শ্রম আইন ২০১০"),
    "MV-EA-2008": ("Maldives Employment Act 2008", "মালদ্বীপ কর্মসংস্থান আইন ২০০৮"),
    "BH-LABOUR-2012": ("Bahrain Labour Law 2012", "বাহরাইন শ্রম আইন ২০১২"),
    "BH-LMRA-2006": ("Bahrain LMRA Law 2006", "বাহরাইন শ্রমবাজার আইন ২০০৬"),
    "SG-EFMA-1990": ("EFMA 1990 (SG)", "বিদেশি জনশক্তি আইন ১৯৯০ (সিঙ্গাপুর)"),
    "SG-EA-1968": ("Employment Act 1968 (SG)", "কর্মসংস্থান আইন ১৯৬৮ (সিঙ্গাপুর)"),
    "SG-PA-2007": ("Passports Act 2007 (SG)", "পাসপোর্ট আইন ২০০৭ (সিঙ্গাপুর)"),
    "EU-CSDDD-2024": ("EU CSDDD 2024", "ইইউ সিএসডিডিডি ২০২৪"),
    "EU-GDPR-2016": ("EU GDPR", "ইইউ জিডিপিআর"),
    "ILO-C029": ("ILO C29", "আইএলও সি২৯"),
    "ILO-C095": ("ILO C95", "আইএলও সি৯৫"),
    "ILO-C181": ("ILO C181", "আইএলও সি১৮১"),
    "ILO-P029": ("ILO Protocol P29", "আইএলও প্রটোকল পি২৯"),
    "UN-ICRMW-1990": ("UN Migrant Workers Conv.", "জাতিসংঘ অভিবাসী শ্রমিক কনভেনশন"),
    "ILO-CEACR-C029-2021": ("ILO CEACR C29, 2021", "আইএলও সিইএসিআর সি২৯, ২০২১"),
    "ILO-CEACR-C087-2023": ("ILO CEACR C87, 2023", "আইএলও সিইএসিআর সি৮৭, ২০২৩"),
    "ILO-CEACR-C098-2023": ("ILO CEACR C98, 2023", "আইএলও সিইএসিআর সি৯৮, ২০২৩"),
    "STD-ILO-FAIR-2019": ("ILO Fair Recruitment 2019", "আইএলও ন্যায্য নিয়োগ ২০১৯"),
    "STD-EPP": ("Employer Pays Principle", "এমপ্লয়ার পেস নীতি"),
    "STD-RBA-2024": ("RBA Code 8.0", "আরবিএ আচরণবিধি ৮.০"),
}


def short_label(sec: Section) -> L10n:
    """"OEMA 2013 · s.31" / "অভিবাসী আইন ২০১৩ · ধারা ৩১". A voluntary code and an ILO observation keep their marker, so the
    short form never reads like a statute either. An act with no short name falls back to `label`."""
    if sec.kind == "company_policy":
        if sec.jurisdiction == "COMPANY":
            company = sec.act_en.split(": ", 1)[0]
            en_act, bn_act = f"{company} policy", f"{company} নীতি"
        else:
            en_act, bn_act = "Employer policy", "কোম্পানির নীতি"
    elif sec.act_key in SHORT_ACT:
        en_act, bn_act = SHORT_ACT[sec.act_key]
    else:
        return label(sec)
    if sec.kind == "standard":
        en_act, bn_act = f"{en_act} (voluntary)", f"{bn_act} (স্বেচ্ছামূলক)"
    if sec.kind == "supervisory":  # its topic heading is too long for the cell; the tooltip has the full label
        en_act, bn_act = f"{en_act} (interpretive)", f"{bn_act} (ব্যাখ্যামূলক)"
    part = _section_part(sec)
    if not part:
        return L10n(en=en_act, bn=bn_act)
    return L10n(en=f"{en_act} · {part[0]}", bn=f"{bn_act} · {part[1]}")


_ID_PART = re.compile(r"^(?:s|a|p)(\d+[A-Z]?)$", re.I)  # "s94", "a40", "p3": how the corpus builds a citation id


def id_label(citation_id: str) -> L10n | None:
    """A name for a citation id the corpus does not hold (the Adversary cited it from memory): "BD-EPZLABOUR-2019-s94"
    -> "EPZ Labour Act 2019 · s.94". Only an act we name in SHORT_ACT and a plain number are read; anything else is
    None, and the caller shows the id itself."""
    act = max((k for k in SHORT_ACT if citation_id.startswith(k + "-")), key=len, default=None)
    m = _ID_PART.match(citation_id[len(act) + 1:]) if act else None
    if not m:
        return None
    kind = "standard" if act.startswith("STD-") else "supervisory" if act.startswith("ILO-CEACR") else "law"
    sec = Section.model_construct(act_key=act, kind=kind, section=m.group(1), jurisdiction="", act_en="", lang="en")
    return short_label(sec)


# ------------------------------------------------------------------ the contract's own clause numbers

# Our ids (C1, C2…) count every piece of the document, the title included, so the clause a contract numbers "4." is C5.
# People see the contract's own number only. Same rules as web/src/lib/labels.ts, which names the clause chips; this names
# the ids inside sentences, once they are served. What is stored, and what goes into a prompt, keeps the ids.
_OWN_NO = re.compile(r"^\s*(?:(?:clause|article)\s+([0-9]{1,3})\b|([0-9]{1,3}(?:\.[0-9]{1,2}){1,2})\s+\S|([0-9]{1,3})\s*[.)]|([০-৯]{1,3})\s*[.।)])", re.I)
_DIVISION = re.compile(r"^\s*(part|schedule|annex(?:ure)?|appendix)\s+([A-Z0-9]{1,3})\b", re.I)
_BN_TO_EN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_DIVISION_BN = {"Part": "অংশ", "Schedule": "তফসিল", "Annex": "সংযুক্তি", "Annexure": "সংযুক্তি", "Appendix": "পরিশিষ্ট"}

ClauseNo = tuple[str | None, tuple[str, str] | None]  # ("4", None), ("1", ("Part", "B")), (None, ("Schedule", "4")), (None, None)


def clause_numbers(clauses: list[Clause]) -> dict[str, ClauseNo]:
    """What the contract calls each clause, by our id: its number, and its part or schedule where that number is used
    twice. (None, None) is the title and the parties, before the first clause."""
    refs: list[ClauseNo] = []
    seen: dict[str, int] = {}
    division, last = None, None
    for c in clauses:
        if head := _DIVISION.match(c.text):
            division = (head.group(1).capitalize(), head.group(2).upper())
            last = (None, division)
        elif m := _OWN_NO.match(c.text):
            no = next(g for g in m.groups() if g).translate(_BN_TO_EN_DIGITS)
            seen[no] = seen.get(no, 0) + 1
            last = (no, division)
        refs.append(last or (None, None))  # no number of its own: the rest of a long clause that was cut
    out = {}
    for c, (no, div) in zip(clauses, refs):
        if no is None:
            out[c.id] = (str(c.index + 1), None) if not seen and div is None else (None, div)
        else:
            out[c.id] = (no, div if seen[no] > 1 else None)
    return out


# ILO conventions are "C29" and "C181" in the same sentences: one of these numbers is a clause only after the word "clause"
_CONVENTIONS = {"29", "87", "95", "97", "98", "100", "105", "111", "138", "143", "155", "181", "182", "187", "188", "189", "190"}
_ID = r"(?<![\w-])C([0-9]{1,3})(?![\w-])"
_CLAUSE_IDS = re.compile(rf"(?P<word>\b[Cc]lauses?\s+|ধারা\s+)?{_ID}(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or|to|ও|এবং)\s+|\s*[&–/]\s*){_ID})*(?P<bn>\s+(?=ধারা))?")


def with_clause_numbers(text: str, numbers: dict[str, ClauseNo]) -> str:
    """"Clause C5 and C9" -> "Clause 4 and 8", "(C5)" -> "(clause 4)"; the title and parties are "the opening part". An id
    the document does not have, and an ILO convention, stay as they are."""

    def name(no: ClauseNo, bn: bool) -> str:
        number, division = no
        kind = (_DIVISION_BN[division[0]] if bn else division[0]) if division else ""
        if number is None:
            return f"{kind} {division[1]}" if division else "শুরুর অংশ" if bn else "the opening part"
        number = number.translate(EN_TO_BN_DIGITS) if bn else number
        return f"{number} ({kind} {division[1]})" if division else number

    def replace(m: re.Match[str]) -> str:
        whole, word = m.group(0), m.group("word") or ""
        ids = re.findall(_ID, whole)
        if any(f"C{i}" not in numbers or (i in _CONVENTIONS and not word) for i in ids):
            return whole
        bn = word.startswith("ধারা") or bool(re.search(r"[\u0980-\u09ff]", text[max(0, m.start() - 12) : m.end() + 12]))
        numbered = [numbers[f"C{i}"][0] is not None for i in ids]
        each = "" if all(numbered) else "ধারা " if bn else "clause "  # "the opening part and clause 4"
        body = re.sub(_ID, lambda x: (each if numbers[f"C{x.group(1)}"][0] else "") + name(numbers[f"C{x.group(1)}"], bn), whole[len(word) :])
        if m.group("bn"):  # "C5 ধারায়"
            return f"{body.rstrip()} নম্বর " if numbered[-1] else f"{body.rstrip()} "
        if each:
            return body[:1].upper() + body[1:] if word[:1] == "C" else body
        return (word or ("ধারা " if bn else "clauses " if len(ids) > 1 else "clause ")) + body

    return _CLAUSE_IDS.sub(replace, text)


def for_reading(result: AnalysisResult) -> AnalysisResult:
    """A copy of the result as people read it: every sentence our agents wrote names clauses by the contract's own numbers.
    Law, quotes, the document itself and the id fields are left alone."""
    numbers = clause_numbers(result.document.clauses)
    out = result.model_copy(deep=True)

    def fix(obj, *names: str) -> None:
        for n in names:
            v = getattr(obj, n)
            if isinstance(v, str):
                setattr(obj, n, with_clause_numbers(v, numbers))
            elif isinstance(v, L10n):
                setattr(obj, n, L10n(en=with_clause_numbers(v.en, numbers), bn=with_clause_numbers(v.bn, numbers)))

    def fix_bench(b) -> None:
        if b is not None:
            fix(b, "question", "majority_opinion", "dissent", "review_reason")
            for o in b.opinions:
                fix(o, "reasoning")

    for r in out.risks:
        fix(r, "title", "finding", "why_non_obvious", "citizen_line", "action", "mitigation_clause")
        fix_bench(r.bench)
    for v in out.ledger:
        fix(v.claim, "proposition")
        fix(v, "note")
        fix_bench(v.bench)
    fix(out.memo, "executive_summary", "summary_bn")
    for i in out.memo.issues:
        fix(i, "heading", "issue", "rule", "application", "conclusion", "mitigation_clause")
    for card in out.citizen.cards:
        card.lines = [L10n(en=with_clause_numbers(x.en, numbers), bn=with_clause_numbers(x.bn, numbers)) for x in card.lines]
    fix(out.citizen, "letter")
    return out
