"""Jurisdiction Router: decides which law packs apply, and which are switched OFF.

Deterministic rules decide first (they are what the tests pin down, e.g. EPZ => the BEPZ
Labour Act 2019 replaces the Labour Act 2006). An LLM then reads the *redacted* text to
fill facts the regexes missed; it may add packs but can never re-enable an excluded one.
"""

from __future__ import annotations

import logging
import math

from ain import countries, ratification
from ain.agents import pay
from ain.llm import LLM, MalformedAnswer
from ain.models import DocFacts, L10n, PackDecision, RouteDecision

log = logging.getLogger(__name__)

PACK_LABELS = {
    "bd_contract": "Contract Act 1872 · Stamp Act 1899 · CPC 1908",
    "bd_labour": "Bangladesh Labour Act 2006 (as amended 2026)",
    "bd_epz": "Bangladesh EPZ Labour Act 2019",
    "bd_migration": "Overseas Employment & Migrants Act 2013 · Trafficking Act 2026",
    "ilo": "ILO C29 · Protocol P29 · C95 · C181 · UN Migrant Workers Convention",
    "bd_fx": "FER Act 1947 · Bangladesh Bank GFET 2018",
    "eu_dd": "EU CSDDD (Directive 2024/1760)",
    "bd_data": "Personal Data Protection Act 2026",
    "eu_data": "EU GDPR (Regulation 2016/679)",
    "std_recruitment": "Fair-recruitment standards: ILO General Principles · Employer Pays Principle · RBA Code (voluntary, not law)",
    "ilo_supervisory": "ILO Committee of Experts (CEACR) observations on Bangladesh (interpretive, not binding)",
    **{c.pack: c.label for c in countries.load_countries()},  # one labour-law pack per destination country
    # and a domestic-worker pack where the general law excludes domestic workers and the corpus has their own law
    **{c.domestic["pack"]: c.domestic["label"]["en"] for c in countries.load_countries() if c.domestic and c.domestic.get("pack")},
}

FACTS_SYSTEM = """You extract facts from a contract for a legal-risk engine.
Personal identifiers have been replaced by placeholders like [NAME_1]; never guess them.
Return ONLY a JSON object with these keys (null when unknown):
doc_type ("employment"|"commercial"|"mixed"|"lease"|"other"), destination_country (country where the worker will work, if abroad from Bangladesh),
is_epz (true only if the workplace is inside a Bangladesh Export Processing Zone), epz_name, is_export_contract, mentions_eu_buyer,
mentions_personal_data, governing_law, salary_amount (number), salary_currency, payment_terms_days (days after shipment),
notice_days (employer termination notice), maternity_days (total maternity leave in days)."""


def decide(facts: DocFacts, text_lower: str) -> RouteDecision:
    packs: list[PackDecision] = []
    excluded: list[PackDecision] = []

    def add(pack: str, reason: str) -> None:
        if pack not in {p.pack for p in packs}:
            packs.append(PackDecision(pack=pack, label=PACK_LABELS[pack], reason=reason))

    add("bd_contract", "General contract law applies to every agreement made in or performed from Bangladesh.")

    abroad = facts.destination_country and facts.destination_country != "Bangladesh"
    if abroad or "recruiting agency" in text_lower or "রিক্রুটিং" in text_lower:
        add("bd_migration", f"Overseas employment of a Bangladeshi worker{' in ' + facts.destination_country if abroad else ''} through a recruiting agency.")
        add("ilo", "International labour standards on forced labour, wage protection, recruitment fees and migrant workers' documents.")
        add("std_recruitment", "Voluntary fair-recruitment standards that many foreign employers and buyers have signed up to.")
    country = countries.by_name(facts.destination_country)
    regime_note, regime_link = None, None
    if country and countries.switches_to_domestic(country, facts.is_domestic):
        d = country.domestic
        ex = d["exclusion"]
        add(d["pack"], f"Domestic work in {country.name['en']}: the {d['label']['en']} governs the job itself.")
        excluded.append(PackDecision(
            pack=country.pack,
            label=PACK_LABELS[country.pack],
            reason=f"Switched OFF: {country.label} Art. {ex['citation_id'].rsplit('-a', 1)[1]} does not cover \"{ex['quote']}\". "
                   f"The {d['label']['en']} applies instead.",
        ))
        regime_note = L10n(**d["note"])
        regime_link = (d.get("explainer") or {}).get("url")
    elif country:
        add(country.pack, f"Place of work is {country.name['en']}; its labour law governs the job itself.")
        if facts.is_domestic:
            regime_note = L10n(
                en=f"This looks like a domestic-work contract. {country.of['en']} domestic-worker law is not in our corpus yet, "
                   "so findings under its general labour law may not apply.",
                bn=f"এটি গৃহকর্মের চুক্তি বলে মনে হচ্ছে। {country.of['bn']} গৃহকর্মী আইন এখনো আমাদের সংগ্রহে নেই, "
                   "তাই সাধারণ শ্রম আইনের ভিত্তিতে পাওয়া ফলাফল এখানে প্রযোজ্য না-ও হতে পারে।",
            )

    employs_in_bd = facts.doc_type in ("employment", "mixed") and not abroad
    if employs_in_bd:
        if facts.is_epz:
            zone = facts.epz_name or "an Export Processing Zone"
            add("bd_epz", f"Workplace is inside {zone}; the BEPZ Labour Act 2019 governs EPZ establishments.")
            excluded.append(
                PackDecision(
                    pack="bd_labour",
                    label=PACK_LABELS["bd_labour"],
                    reason=f"Switched OFF: workplace is in {zone}. The BEPZ Labour Act 2019 applies instead and s.3 gives it overriding effect.",
                )
            )
        else:
            add("bd_labour", "Employment in Bangladesh outside any EPZ: the Labour Act 2006 applies.")

    if facts.is_export_contract:
        add("bd_fx", "Export of goods from Bangladesh: export proceeds must be repatriated under FX regulation.")
    if facts.mentions_eu_buyer and ("due diligence" in text_lower or "csddd" in text_lower or "code of conduct" in text_lower):
        add("eu_dd", "An EU buyer imposes human-rights due diligence obligations through the contract.")
    if facts.mentions_personal_data:
        add("bd_data", "Workers' personal data is processed or transferred.")
        if facts.mentions_eu_buyer:
            add("eu_data", "Personal data flows to a party in the European Union.")
    if {"bd_migration", "bd_labour", "bd_epz"} & {p.pack for p in packs}:
        add("ilo_supervisory", "How the ILO's supervisory body reads the conventions Bangladesh ratified, applied to Bangladesh.")
    labour = {"bd_migration", "bd_labour", "bd_epz"} | {p for c in countries.load_countries() for p in countries.packs_of(c)}
    note = None if labour & {p.pack for p in packs} else SCOPE_NOTE
    return RouteDecision(packs=packs, excluded=excluded, scope_note=note, regime_note=regime_note, regime_link=regime_link,
                         parties=ratification.parties(country.code if country else None))


# Jukti is built for one niche: employment and migrant-worker contracts (and the supply contracts that bind factories).
SCOPE_NOTE = L10n(
    en="Jukti is built for employment and migrant-worker contracts. This document has no employment terms, so only "
    "general checks ran (Contract Act, foreign exchange, data transfer). A commercial NDA, MSA or lease still needs a lawyer's full review.",
    bn="যুক্তি চাকরি ও প্রবাসী কর্মীর চুক্তির জন্য তৈরি। এই দলিলে চাকরির শর্ত নেই, তাই শুধু সাধারণ যাচাই হয়েছে "
    "(চুক্তি আইন, বৈদেশিক মুদ্রা, তথ্য স্থানান্তর)। বাণিজ্যিক চুক্তি বা ভাড়ার চুক্তি একজন আইনজীবীকে দিয়ে পুরোটা দেখিয়ে নিন।",
)


def _fake_facts(facts: DocFacts) -> dict:
    return {}


async def refine_facts(llm: LLM, facts: DocFacts, redacted_text: str) -> DocFacts:
    """Fill gaps the regexes left, using the redacted text only."""
    try:
        data = await llm.json(
            role="fast",
            system=FACTS_SYSTEM,
            user=redacted_text[:12000],
            task="facts",
            agent="Jurisdiction Router",
            fake=lambda: _fake_facts(facts),
        )
    except MalformedAnswer as e:  # the facts the regexes found still stand
        log.warning("Jurisdiction Router: no usable answer: %s", e)
        data = {}
    merged = facts.model_copy()
    for key in ("destination_country", "epz_name", "governing_law", "salary_currency"):
        if getattr(merged, key) is None and isinstance(data.get(key), str) and data[key].strip():
            setattr(merged, key, data[key].strip())
    country = countries.by_name(merged.destination_country)  # "KSA", "Dubai" -> the registry's name
    if country:
        merged.destination_country = country.name["en"]
    if merged.salary_currency:  # "MYR", "Taka" -> the code the legal figures are kept under
        merged.salary_currency = pay.currency(merged.salary_currency, country)
    for key in ("salary_amount", "payment_terms_days", "notice_days", "maternity_days"):
        val = data.get(key)
        if getattr(merged, key) is None and isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val) and val > 0:
            setattr(merged, key, float(val) if key == "salary_amount" else int(val))
    if facts.salary_amount is None and merged.salary_amount is not None:  # the model gives a number, not what it is paid for
        period = merged.pay_period or pay.period_of(redacted_text, merged.salary_amount, country)
        if period != "month":
            merged.salary_amount, merged.pay_period = None, period
    for key in ("is_export_contract", "mentions_eu_buyer", "mentions_personal_data"):
        if data.get(key) is True:
            setattr(merged, key, True)
    if merged.doc_type == "unknown" and data.get("doc_type"):
        merged.doc_type = str(data["doc_type"])
    # EPZ status is only accepted from the LLM when the text actually names a zone (guards against hallucinated EPZ)
    if data.get("is_epz") is True and not merged.is_epz and ("epz" in redacted_text.lower() or "processing zone" in redacted_text.lower()):
        merged.is_epz = True
    return merged
