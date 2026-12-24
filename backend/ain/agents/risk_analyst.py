"""Risk Analyst: runs the YAML playbook over the clauses.

Each rule is a hypothesis with a trigger (regex on clauses, absence in the document, or a
deterministic fact check). Regex hits are confirmed by an LLM reading only the candidate
clause(s); fact checks need no LLM. The legal propositions attached to a risk come from the
rule's anchors (citation_ids into the corpus); the verifier still checks every one of them.
"""

from __future__ import annotations

import logging
import asyncio
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache

import yaml

from ain import config, countries
from ain.llm import LLM, MalformedAnswer, str_items
from ain.agents import ledger
from ain.models import Claim, Clause, DocFacts, L10n, Promises, Risk, RouteDecision, WageCalc
from ain.naming import EN_TO_BN_DIGITS, amount
from ain.retrieval import nfc

log = logging.getLogger(__name__)

CHECK_SYSTEM = """You are a careful contract lawyer. You get ONE question and the text of one or more contract clauses
(personal data is replaced by placeholders). Answer ONLY from the clause text.
Return JSON: {"applies": true|false, "clause_ids": ["C3", ...], "finding": "one or two sentences quoting or describing what the clause says"}"""


@dataclass
class Rule:
    id: str
    category: str
    severity: str
    packs: list[str]
    title: dict
    trigger: dict
    question: str
    citizen_line: dict
    action: dict
    mitigation: str = ""
    why_non_obvious: str = ""
    clash: str | None = None
    exclude_packs: list[str] = field(default_factory=list)
    unless: list[str] = field(default_factory=list)  # rules that go first: a clause one of them has named is theirs (run_text_rules)
    anchors: list[dict] = field(default_factory=list)
    anchors_by_pack: dict[str, list[dict]] = field(default_factory=dict)
    pack_anchors: dict[str, list[dict]] = field(default_factory=dict)  # routed pack (a destination country, standards) -> extra anchors
    pack_texts: dict[str, dict] = field(default_factory=dict)  # routed pack -> wording that replaces the rule's own fields
    flag: str | None = None  # a config.yaml flag the rule needs; while it is off the rule is not in any prompt either

    def active(self, packs: set[str]) -> bool:
        if self.flag and not RULE_FLAGS[self.flag]():
            return False
        return bool(set(self.packs) & packs) and not set(self.exclude_packs) & packs

    def worded_for(self, packs: set[str]) -> "Rule":
        """The rule with a routed pack's own wording (a law whose cap covers only some deductions); itself otherwise."""
        texts = {k: v for pack, group in self.pack_texts.items() if pack in packs for k, v in group.items()}
        return replace(self, **texts) if texts else self

    def anchors_for(self, packs: set[str]) -> list[dict]:
        base = self.anchors
        if self.anchors_by_pack:
            base = []
            for pack in ("bd_epz", "bd_labour"):  # EPZ regime first: it overrides the Labour Act
                if pack in packs and pack in self.anchors_by_pack:
                    base = self.anchors_by_pack[pack]
                    break
        # the host country's law applies on top of Bangladesh law and ILO standards
        return base + [a for pack, group in self.pack_anchors.items() if pack in packs for a in group]


# read at call time, so the Adversary's rule list (and its cache key) stays as it was while a flag is off
RULE_FLAGS = {"ledger.enabled": lambda: config.ledger_enabled()}


@lru_cache
def load_rules() -> list[Rule]:
    rules: list[Rule] = []
    for path in sorted(config.PLAYBOOK_DIR.glob("*.yaml")):
        for raw in yaml.safe_load(path.read_text(encoding="utf-8")):
            rules.append(Rule(**raw))
    return rules


# ------------------------------------------------------------------ fact checks (deterministic)


def _notice_short(facts: DocFacts, wage: WageCalc | None) -> str | None:
    if facts.notice_days is not None and facts.notice_days < 120:
        return f"The document gives {facts.notice_days} days' notice of termination; the statutory minimum for a permanent worker is 120 days."
    return None


def _maternity_short(facts: DocFacts, wage: WageCalc | None, packs: set[str]) -> str | None:
    if facts.maternity_days is None:
        return None
    required = 112 if "bd_epz" in packs else 120
    if facts.maternity_days < required:
        regime = "8 weeks before + 8 weeks after delivery (EPZ Labour Act)" if "bd_epz" in packs else "60 days before + 60 days after delivery (Labour Act as amended 2026)"
        return f"The document grants {facts.maternity_days} days ({facts.maternity_days // 7} weeks) of maternity leave; the statute requires {required} days: {regime}."
    return None


def _payment_long(facts: DocFacts, wage: WageCalc | None) -> str | None:
    if facts.payment_terms_days is not None and facts.payment_terms_days > 120:
        return f"Invoices are payable {facts.payment_terms_days} days after shipment, beyond the four-month (about 120-day) repatriation period."
    return None


def _below_min(facts: DocFacts, wage: WageCalc | None) -> str | None:
    if wage and wage.below_minimum:
        return f"Basic salary is {wage.currency} {amount(wage.promised)} per month, {wage.currency} {amount(wage.shortfall)} below the {wage.currency} {amount(wage.minimum_wage)} minimum wage."
    return None


def _over_cap(facts: DocFacts, wage: WageCalc | None) -> str | None:
    if wage and wage.over_cap and wage.capped_deductions is not None:
        return (
            f"Monthly deductions for {wage.capped_for('en')} total {wage.currency} {amount(wage.capped_deductions)} ({wage.capped_pct}% of the salary); "
            f"the legal cap on them is {wage.deduction_cap_pct:.0f}%. With every deduction the worker keeps {wage.currency} {amount(wage.net)}."
        )
    if wage and wage.over_cap:
        return (
            f"Monthly deductions total {wage.currency} {amount(wage.monthly_deductions)} ({wage.pct_deducted}% of the salary); "
            f"the worker keeps {wage.currency} {amount(wage.net)}. The legal cap is {wage.deduction_cap_pct:.0f}%."
        )
    return None


def hours_limit(packs: set[str]) -> dict | None:
    """The routed destination's limit on the hours a contract may require ({day, week, citation_id}), if we have one."""
    country = countries.routed_country(packs)
    return countries.figure(country, "hours_limit", packs) if country else None


def _hours_over(facts: DocFacts, wage: WageCalc | None, packs: set[str]) -> str | None:
    """Normal hours on paper above the limit; weekly hours only where the contract states them (never days × hours)."""
    limit = hours_limit(packs)
    if limit is None:
        return None
    over = []
    if facts.hours_per_day is not None and limit.get("day") and facts.hours_per_day > limit["day"]:
        over.append(f"{facts.hours_per_day} hours a day (the limit is {limit['day']})")
    if facts.hours_per_week is not None and limit.get("week") and facts.hours_per_week > limit["week"]:
        over.append(f"{facts.hours_per_week} hours a week (the limit is {limit['week']})")
    return f"The contract sets normal working hours of {' and '.join(over)}." if over else None


def _promise_gap(facts: DocFacts, wage: WageCalc | None, promises: Promises | None) -> str | None:
    gaps = ledger.pay_benefit_gaps(facts, wage, promises)
    return " ".join(gaps) + " (What the worker was told comes from the worker's own account.)" if gaps else None


def run_fact_check(name: str, facts: DocFacts, wage: WageCalc | None, packs: set[str], promises: Promises | None = None) -> str | None:
    if name == "maternity_short":
        return _maternity_short(facts, wage, packs)
    if name == "promise_gap":
        return _promise_gap(facts, wage, promises)
    if name == "hours_over_limit":
        return _hours_over(facts, wage, packs)
    return {"notice_short": _notice_short, "payment_terms_long": _payment_long, "below_min_wage": _below_min, "deduction_over_cap": _over_cap}[name](facts, wage)


FACT_CLAUSE_HINTS = {
    "notice_short": r"notice",
    "maternity_short": r"maternity|প্রসূতি",
    "payment_terms_long": r"payment|days after",
    "below_min_wage": r"salary|wage|বেতন",
    "deduction_over_cap": r"deduct",
    "promise_gap": r"salary|wage|deduct|ticket|বেতন",
    "hours_over_limit": r"\bhours?\b[^.]{0,20}\b(?:per|a|each)\s+(?:day|week)",
}


# ------------------------------------------------------------------ helpers


class _Blanks(dict):
    def __missing__(self, key: str) -> str:  # leave unknown {placeholders} as they are
        return "{" + key + "}"


def _placeholders(packs: set[str], wage: WageCalc | None) -> dict[str, _Blanks]:
    """Values for {country}, {country_of}, {currency}, {min_wage} and {cap} in rule texts, per language."""
    country = countries.routed_country(packs)
    min_wage = countries.figure(country, "min_wage", packs) if country else None
    deduction_cap = countries.figure(country, "deduction_cap", packs) if country else None
    out = {}
    for lang in ("en", "bn"):
        vals = _Blanks()
        if country:
            vals.update(country=country.name[lang], country_of=country.of[lang], currency=country.currency)
            if min_wage:
                vals["min_wage"] = f"{min_wage['amount']:,}"
            if deduction_cap:
                cap = f"{deduction_cap['pct']}"
                vals["cap"] = cap.translate(EN_TO_BN_DIGITS) if lang == "bn" else cap
        if wage and wage.currency:
            vals["currency"] = wage.currency
        out[lang] = vals
    return out


def _l10n(texts: dict, vals: dict[str, _Blanks]) -> L10n:
    return L10n(**{lang: text.format_map(vals[lang]) for lang, text in texts.items()})


def _risk_from_rule(
    rule: Rule, n: int, finding: str, clause_ids: list[str], packs: set[str], wage: WageCalc | None = None
) -> tuple[Risk, list[Claim]]:
    rid = f"R{n}"
    rule = rule.worded_for(packs)
    vals = _placeholders(packs, wage)
    claims = [
        Claim(id=f"{rid}.{i + 1}", risk_id=rid, proposition=a["proposition"], citation_id=a["citation_id"], quote=a.get("quote"), origin="playbook")
        for i, a in enumerate(rule.anchors_for(packs))
    ]
    risk = Risk(
        id=rid,
        rule_id=rule.id,
        origin="calculator" if rule.trigger.get("fact") in ("below_min_wage", "deduction_over_cap") else "playbook",
        category=rule.category,
        title=_l10n(rule.title, vals),
        severity=rule.severity,  # type: ignore[arg-type]
        clause_ids=clause_ids,
        finding=finding,
        why_non_obvious=rule.why_non_obvious.format_map(vals["en"]),
        citizen_line=_l10n(rule.citizen_line, vals),
        action=_l10n(rule.action, vals),
        mitigation_clause=rule.mitigation.format_map(vals["en"]),
        clash=rule.clash,
        claim_ids=[c.id for c in claims],
    )
    return risk, claims


def _plain(text: str) -> str:
    """Text the way the triggers are written: Bangla letters in one form, and one space where a PDF breaks the line."""
    return re.sub(r"\s+", " ", nfc(text))


def _matching_clauses(rule: Rule, clauses: list[Clause]) -> list[Clause]:
    pats = [re.compile(nfc(p), re.I | re.S) for p in rule.trigger.get("regex", [])]
    return [c for c in clauses if any(p.search(_plain(c.text)) for p in pats)]


def _missing_term(rule: Rule, clauses: list[Clause]) -> list[Clause]:
    """For an `absent` trigger: the clauses to show the LLM when NO clause has the protective term, else []."""
    if not rule.trigger.get("absent"):
        return []
    text = _plain("\n".join(c.text for c in clauses))
    if any(re.search(nfc(p), text, re.I | re.S) for p in rule.trigger["absent"]):
        return []
    hint = re.compile(rule.trigger.get("hint", "."), re.I)
    return [c for c in clauses if hint.search(c.text)][:3] or clauses[:1]


async def _confirm(llm: LLM, rule: Rule, hits: list[Clause], redact, absence: bool = False) -> tuple[bool, list[str], str]:
    body = "\n\n".join(f"[{c.id}] {redact(c.text)}" for c in hits)
    first = redact(hits[0].text).replace("\n", " ")

    excerpt = first if len(first) <= 220 else first[:217].rsplit(" ", 1)[0].rstrip(",;:") + "…"

    def fake() -> dict:
        finding = rule.trigger.get("absent_finding") if absence else None
        return {"applies": True, "clause_ids": [c.id for c in hits], "finding": finding or f"Clause {hits[0].id}: “{excerpt}”"}

    try:
        data = await llm.json(
            role="reasoner",
            system=CHECK_SYSTEM,
            user=f"QUESTION: {rule.question}\n\nCLAUSES:\n{body}",
            task=f"risk_check:{rule.id}",
            agent="Risk Analyst",
            fake=fake,
        )
    except MalformedAnswer as e:  # the rule's trigger did match: keep the risk, since the 4 gates still check it, not hide it
        log.warning("Risk Analyst: %s kept unconfirmed: %s", rule.id, e)
        data = fake()
    ids = [i for i in str_items(data.get("clause_ids")) if any(c.id == i for c in hits)] or [hits[0].id]
    return bool(data.get("applies")), ids, str(data.get("finding") or "").strip() or fake()["finding"]


# a long document can match a rule in dozens of clauses; the first few are enough to confirm it, and keep the call small
MAX_HITS = 6


# ------------------------------------------------------------------ public API


async def run_text_rules(llm: LLM, clauses: list[Clause], route: RouteDecision, redact, start: int = 1) -> tuple[list[Risk], list[Claim]]:
    """Regex- and absence-triggered rules, confirmed by the LLM in parallel. A rule with `unless` waits for the rules it
    names, and looks only at the clauses they did not take."""
    packs = route.pack_ids
    named: dict[str, set[str]] = {}  # rule id -> the clauses its finding is about

    async def check(rules: list[Rule]) -> list[tuple[Rule, list[str], str]]:
        jobs = []
        for rule in rules:
            taken = {cid for other in rule.unless for cid in named.get(other, ())}
            if hits := _matching_clauses(rule, [c for c in clauses if c.id not in taken]):
                jobs.append((rule, hits[:MAX_HITS], False))
            elif missing := _missing_term(rule, clauses):
                jobs.append((rule, missing, True))
        results = await asyncio.gather(*(_confirm(llm, rule, hits, redact, absence) for rule, hits, absence in jobs))
        found = [(rule, ids, finding) for (rule, _, _), (applies, ids, finding) in zip(jobs, results) if applies]
        named.update({rule.id: set(ids) for rule, ids, _ in found})
        return found

    rules = [r for r in load_rules() if r.active(packs) and {"regex", "absent"} & r.trigger.keys() and r.anchors_for(packs)]
    found = await check([r for r in rules if not r.unless])
    found += await check([r for r in rules if r.unless])
    risks: list[Risk] = []
    claims: list[Claim] = []
    for n, (rule, ids, finding) in enumerate(found, start):
        risk, cl = _risk_from_rule(rule, n, finding, ids, packs)
        risks.append(risk)
        claims += cl
    return risks, claims


def run_fact_rules(
    facts: DocFacts, wage: WageCalc | None, clauses: list[Clause], route: RouteDecision, start: int, promises: Promises | None = None
) -> tuple[list[Risk], list[Claim]]:
    packs = route.pack_ids
    risks: list[Risk] = []
    claims: list[Claim] = []
    n = start
    for rule in load_rules():
        name = rule.trigger.get("fact")
        if not name or not rule.active(packs) or not rule.anchors_for(packs):
            continue
        finding = run_fact_check(name, facts, wage, packs, promises)
        if not finding:
            continue
        hint = re.compile(FACT_CLAUSE_HINTS[name], re.I)
        ids = [c.id for c in clauses if hint.search(c.text)][:2]
        risk, cl = _risk_from_rule(rule, n, finding, ids, packs, wage)
        risks.append(risk)
        claims += cl
        n += 1
    return risks, claims
