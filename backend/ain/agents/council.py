"""LLM Council chat: the user talks to the three Virtual Bench members - Sunny, Regal and Grey.

Each member answers in character, but only from a CONTEXT block built from the finished,
already-redacted analysis (risks, bench rulings and the statute text of verified ledger
rows). A member may cite only citation_ids that appear in that context; anything else is
stripped after the call, so the chat can never introduce a section the gates did not see.

Round 1 (`chat`): each chosen member answers with a one-line position, a confidence and a reply.
Round 2 (`deliberate`): each member reads the colleagues' round-1 answers and responds - agreeing,
challenging or revising - then the Chief Justice (the bench's chairman model) writes a ruling:
consensus, the points still in dispute, and one concrete next step. The same grounding and
citation stripping apply to both rounds. Answers can be in English or simple Bangla.

Evidence gate: LLM judges drift under peer pressure, so a change of view counts only if something new supports it. Every
round-2 revision is checked in code (`_check_revision`), never taken on the model's word: it must name a section in that
member's `allowed` list or a clause of the contract, new to that member since round 1, with a quote that passes the
verifier's fidelity gate. Otherwise it is a "pressure" revision: it is still shown, but the member's round-1 view stands for
the Chief Justice and the vote tally (`_counted`). A change the member did not declare is pressure too; it is read from
the structured fields (severity, and verdict or stance), never from the free-text position, which members reword freely.

Round 2 can see more than round 1, or there would be nothing new to cite: a few in-force sections retrieved for the risk
(`extra_sections`), and the contract clauses at issue. Those sections have not been through the 4 gates for this risk, so
they stay out of the Chief Justice's citable list and the UI marks a revision resting on one. This is the one way the
council reaches beyond the verified ledger, and the sections still come only from retrieval.
"""

from __future__ import annotations

import asyncio

from ain import config, countries
from ain.agents import pay
from ain.agents.bench import BY_ID, MIN_QUOTE_CHARS, PERSONAS, SEV, Persona, _fake_quote, cited_text, model_name, window
from ain.agents.verifier import gate_currency, quote_score
from ain.llm import LLM, LLMError, str_items
from ain.models import (
    AnalysisResult,
    BenchOpinion,
    ChangedBecause,
    ChatTurn,
    Clause,
    CouncilDisagreement,
    CouncilMember,
    CouncilReply,
    CouncilRuling,
    CouncilVote,
    Risk,
    Section,
    Verification,
)
from ain.retrieval import get_corpus, tokenize

HISTORY_TURNS = 8
EXCERPT_CHARS = 300  # per citation, whole-contract round 2 only: enough to quote, small enough for Groq's 8k tokens a minute
EXTRA_SECTIONS = 5  # at most, for one risk in round 2 (3-5 when the corpus has that many in force and in scope)
EXTRA_CHARS = 800  # of each of those sections
EXTRA_CLAUSES = 3  # further contract clauses shown in round 2, beyond the ones at issue
CLAUSE_CHARS = 500
CLAUSE_BUDGET = 3000  # all contract text in one round-2 prompt
REPLY_CHARS = 1500  # of a member's answer: kept, and read back from the browser for round 2
VERDICTS = ("supports", "rejects")
STANCES = ("sign", "renegotiate", "do_not_sign")

LANGUAGE = {
    "en": "Write in plain English.",
    "bn": "Write in simple, everyday Bangla (বাংলা) that a worker with little schooling can follow. Keep Act names and "
    "section numbers as they appear in the CONTEXT.",
}
CONFIDENCE = ("high", "medium", "low")

CHAT_SYSTEM = """You are a member of a three-member legal council that has reviewed a contract for the weaker party.
{personality}
Answer the user's latest message in character, in at most 120 words. {language}
Rely ONLY on the CONTEXT below; do not use outside knowledge of the law. You may cite only citation_ids that appear
in the CONTEXT, never any other section or act. Put citation_ids in the "citations" list, not in the reply text.
If the question needs law that is not in the CONTEXT, say so in your voice.
You may refer to what the other council members said in the conversation. This is information, not formal legal advice.
"position" is your answer in one short line (at most 12 words), e.g. "Do not sign until clause 4 is removed".
"confidence" is how sure the CONTEXT lets you be: "high", "medium" or "low".{rating_rule}
"clause_ids" lists the contract clauses your answer relies on, e.g. ["C4"].
Return JSON: {{"position": "...", "reply": "...", "confidence": "high|medium|low",{rating_key} "clause_ids": ["C4", ...], "citations": ["citation_id", ...]}}"""

REBUTTAL_SYSTEM = """You are a member of a three-member legal council that has reviewed a contract for the weaker party.
{personality}
The user asked a question and every member answered (COLLEAGUES' ANSWERS below). This is the deliberation round.
Read your colleagues' answers against the CONTEXT. In at most 90 words, in character: say where you agree, challenge
anything you think the CONTEXT does not support or that overstates or understates the risk, and say plainly whether
you change your own position. {language}
Rely ONLY on the CONTEXT; you may cite only citation_ids that appear in it (in "citations", not in the text).
"responds_to" names the colleague whose answer you mainly react to - "happy" (Sunny), "proud" (Regal) or "gloomy" (Grey).
If you change your view, set "revised" to true and give "changed_because": either {{"citation_id": "...", "quote": "..."}} for a
section you did not cite in your first answer, or {{"clause_id": "...", "quote": "..."}} for a contract clause you did not rely
on in your first answer. The quote is a short phrase copied exactly from that section's or clause's text.{rating_rule}
Return JSON: {{"position": "your position now, at most 12 words", "reply": "...", "revised": true|false,
"changed_because": {{...}} or null,{rating_key}
"responds_to": "happy|proud|gloomy", "confidence": "high|medium|low", "citations": ["citation_id", ...]}}"""

RULING_SYSTEM = """You are the Chief Justice of a three-member legal council (Sunny the optimist, Regal the textualist,
Grey the sceptic). You have read the user's question and both rounds of the council's discussion.
Write the council's ruling for the user. {language}
- COUNTED POSITIONS is what each member's vote counts as. REVISIONS says which changes of view counted and why. A member
  whose revision did not count keeps their first position and severity: do not weigh the position they claimed.
- "agreement": "unanimous" if all three counted positions are the same, "majority" if two agree, otherwise "split".
- "consensus": 1-2 sentences on what the council agrees on.
- "disagreements": up to 3 points still in dispute, each {{"point": "...", "members": ["happy"|"proud"|"gloomy", ...]}}
  naming the members on the differing side; [] if none. Weigh reasoning, not mood.
- "next_step": one concrete thing the user should do next.
Rely ONLY on the CONTEXT and what the members said; cite only citation_ids that appear in the CONTEXT.
Return JSON: {{"agreement": "...", "consensus": "...", "disagreements": [...], "next_step": "...", "citations": [...]}}"""

# What a member's view is, in fields code can compare: a risk has a severity and a verdict, the whole contract a stance.
RISK_RULE = """
"severity" is how serious this risk is for the weaker party: "low", "medium", "high" or "critical".
"verdict" is "supports" if the CONTEXT bears out this risk's finding, "rejects" if it does not."""
RISK_KEY = ' "severity": "low|medium|high|critical", "verdict": "supports|rejects",'
WHOLE_RULE = """
"stance" is your overall advice on this contract: "sign", "renegotiate" or "do_not_sign"."""
WHOLE_KEY = ' "stance": "sign|renegotiate|do_not_sign",'


def _rating_slots(risk: Risk | None) -> dict[str, str]:
    return {"rating_rule": RISK_RULE if risk else WHOLE_RULE, "rating_key": RISK_KEY if risk else WHOLE_KEY}


def chat_mode(result_mode: str) -> str:
    """New questions are never in the replay cache, so chat goes live whenever the bench roles have a key."""
    if result_mode not in ("live", "replay"):
        return "fake"
    llm = LLM(mode="live")
    try:
        for p in PERSONAS:
            llm.resolve(p.role)
    except LLMError:
        return "fake"
    return "live"


def members(llm: LLM) -> list[CouncilMember]:
    return [
        CouncilMember(id=p.id, name=p.name, title=p.title, tagline=p.tagline, seat=p.seat, model=model_name(llm, p.role), lens=p.lens_label)
        for p in PERSONAS
    ]


def _rows(result: AnalysisResult, risk_id: str) -> list[Verification]:
    return [v for v in result.ledger if v.claim.risk_id == risk_id and v.verdict in ("verified", "partial") and v.section]


def _own(risk: Risk, p: Persona) -> BenchOpinion | None:
    if not risk.bench:
        return None
    return next((o for o in risk.bench.opinions if o.persona == p.id), None)


def build_context(result: AnalysisResult, risk: Risk | None, p: Persona | None, excerpts: bool = False) -> tuple[str, list[str]]:
    """The CONTEXT block for one member (or, with p=None, for the Chief Justice), and the citation_ids it may cite.
    `excerpts`: a whole-contract context also shows a little of each section's text, so that round 2 has text to quote."""
    allowed: list[str] = []
    lines = [f"DOCUMENT: {result.document.name}"]
    if risk is not None:
        lines += [
            f"RISK {risk.id}: {risk.title.en} (severity {risk.severity}, status {risk.status})",
            f"FINDING: {risk.finding}",
        ]
        if risk.clause_ids:
            lines.append(f"CLAUSES AT ISSUE: {', '.join(risk.clause_ids)}")
        if risk.clash:
            lines.append(f"CLASH: {risk.clash}")
        if risk.action.en:
            lines.append(f"RECOMMENDED ACTION: {risk.action.en}")
        if risk.bench:
            b = risk.bench
            lines.append(f"COUNCIL RULING {b.vote}: {b.majority_verdict}, severity {b.majority_severity}. {b.majority_opinion}")
            if b.dissent:
                lines.append(f"DISSENT: {b.dissent}")
            for o in b.opinions:
                who = "YOUR OPINION" if p and o.persona == p.id else f"{o.name or o.seat}'s opinion"
                lines.append(f"{who}: {o.verdict}, severity {o.severity}. {o.reasoning}")
        for v in _rows(result, risk.id):
            s = v.section
            assert s is not None
            allowed.append(s.citation_id)
            lines.append(
                f"\n[{s.citation_id}] {s.act_en}, s.{s.section} - {s.heading} ({v.verdict})\n"
                f"CLAIM: {v.claim.proposition}\nTEXT: {cited_text(s, v.claim)}"  # the whole section, as the judges read it
            )
    else:
        lines.append("RISKS FOUND:")
        for r in result.risks:
            if r.status == "dropped":
                continue
            vote = f"; council {r.bench.vote}" if r.bench else ""
            mine = _own(r, p) if p else None
            mine_s = f"; you rated it {mine.severity}" if mine else ""
            lines.append(f"- {r.id} {r.title.en} (severity {r.severity}{vote}{mine_s}): {r.finding}")
        lines.append("VERIFIED CITATIONS:")
        for v in result.ledger:
            if v.verdict in ("verified", "partial") and v.section and v.section.citation_id not in allowed:
                allowed.append(v.section.citation_id)
                s = v.section
                lines.append(f"- [{s.citation_id}] {s.act_en}, s.{s.section} - {s.heading}: {v.claim.proposition}")
                if excerpts:
                    lines.append(f"  TEXT: {_short(window(s.text, v.claim.proposition, EXCERPT_CHARS, v.claim), EXCERPT_CHARS)}")
    return "\n".join(lines), allowed


SEV_BN = {"critical": "অত্যন্ত গুরুতর", "high": "গুরুতর", "medium": "মাঝারি", "low": "কম"}


def _short(text: str, n: int = 160) -> str:
    return text if len(text) <= n else text[: n - 3].rsplit(" ", 1)[0] + "…"


def _focus(result: AnalysisResult, risk: Risk | None) -> Risk | None:
    live = [r for r in result.risks if r.status != "dropped"]
    return risk or (live[0] if live else None)


def _fake_reply(p: Persona, result: AnalysisResult, risk: Risk | None, allowed: list[str], language: str = "en") -> dict:
    r = _focus(result, risk)
    cite = allowed[:1]
    if r is None:
        text = {
            "en": {
                "happy": "Good news: nothing in this document survived verification as a risk. Read it calmly and sign with a clear head.",
                "proud": "I have examined the record. No risk survived the gates, and I stand by that conclusion.",
                "gloomy": "No verified risk this time. I remain uneasy; keep a copy and watch how the terms are applied.",
            },
            "bn": {
                "happy": "সুখবর: যাচাইয়ের পর এই চুক্তিতে কোনো ঝুঁকি টেকেনি। মন শান্ত রেখে পড়ে তারপর সই করুন।",
                "proud": "আমি নথিটি পরীক্ষা করেছি। যাচাইয়ে কোনো ঝুঁকি টেকেনি, আমি এই সিদ্ধান্তে অটল।",
                "gloomy": "এবার কোনো যাচাই করা ঝুঁকি নেই। তবু আমি নিশ্চিন্ত নই; একটি কপি নিজের কাছে রাখুন।",
            },
        }[language][p.id]
        position = {"en": "No verified risk; safe to sign with care", "bn": "যাচাই করা ঝুঁকি নেই; সাবধানে সই করা যায়"}[language]
        return {"position": position, "reply": text, "confidence": "medium", "citations": [], "stance": "sign"}
    mine = _own(r, p)
    sev = mine.severity if mine else r.severity
    if language == "bn":
        sb = SEV_BN.get(sev, sev)
        text = {
            "happy": f"আগে ভালো খবর: \"{r.title.bn}\" ঠিক করা যায়। {r.action.bn} আমি এটাকে {sb} বলেছি, আর আইন আপনার পক্ষে।",
            "proud": f"আইনের ভাষা পরিষ্কার: \"{r.title.bn}\" একটি {sb} বিষয়। {r.citizen_line.bn} আমার পড়া সঠিক, আমি এতে অটল।",
            "gloomy": f"আমার ভয়, \"{r.title.bn}\" বাস্তবে ক্ষতি করবে। {r.citizen_line.bn} এটা অন্তত {sb}। এভাবে সই করবেন না।",
        }[p.id]
        position = {"happy": "ঠিক করা যায়; আগে শর্তটি বদলান", "proud": f"ঝুঁকিটি {sb}, আইন স্পষ্ট", "gloomy": "এভাবে সই করবেন না"}[p.id]
    else:
        finding = _short(r.finding)
        text = {
            "happy": f"Good news first: \"{r.title.en}\" can be fixed. {r.action.en} I rated it {sev}, and the law here is on your side.",
            "proud": f"As the statute makes plain, \"{r.title.en}\" is a {sev} matter. {finding} My reading is correct, and I keep it.",
            "gloomy": f"I fear \"{r.title.en}\" will hurt in practice. {finding} I would call it {sev}, at least. Do not sign it as it stands.",
        }[p.id]
        position = {
            "happy": "Fixable: negotiate this term before signing",
            "proud": f"A {sev} risk; the statute is clear",
            "gloomy": "Do not sign it as it stands",
        }[p.id]
    confidence = {"happy": "medium", "proud": "high", "gloomy": "high"}[p.id]
    rating = {"severity": sev, "verdict": "supports"} if risk else {"stance": "do_not_sign" if p.id == "gloomy" else "renegotiate"}
    return {"position": position, "reply": text, "confidence": confidence, "citations": cite, **rating}


def _history(turns: list[ChatTurn]) -> str:
    out = []
    for t in turns[-HISTORY_TURNS:]:
        who = "USER" if t.speaker == "user" else (BY_ID[t.speaker].name if t.speaker in BY_ID else t.speaker)
        out.append(f"{who}: {t.text}")
    return "\n".join(out)


def _cites(out: dict, allowed: list[str]) -> list[str]:
    cites = out.get("citations") if isinstance(out.get("citations"), list) else []
    return list(dict.fromkeys(c for c in cites if isinstance(c, str) and c in allowed))


def _strip_ids(text: str, ids: list[str]) -> str:
    """Models sometimes paste citation_ids into prose; the UI shows them as chips instead."""
    for c in sorted(ids, key=len, reverse=True):  # "…-s23" before "…-s2", which is a part of it
        text = text.replace(f" ({c})", "").replace(f"({c})", "").replace(f"[{c}]", "").replace(c, "")
    return " ".join(text.split())


def _sections(result: AnalysisResult, allowed: list[str]) -> dict[str, Section]:
    """From the ledger, not the corpus: an uploaded policy's sections exist only in that job's overlay."""
    return {v.section.citation_id: v.section for v in result.ledger if v.section and v.section.citation_id in allowed}


def _choice(out: dict, key: str, options: tuple | list) -> str | None:
    s = out.get(key)
    s = s.strip().lower() if isinstance(s, str) else None
    return s if s in options else None


def _declared(out: dict) -> bool:
    r = out.get("revised")
    return r.strip().lower() == "true" if isinstance(r, str) else r is True


def _quote_matches(quote: str, text: str) -> bool:
    """The verifier's fidelity check (G2) and threshold. A trivial phrase is refused first: "the" scores 100 on any text."""
    quote = " ".join(quote.split())
    return len(quote) >= MIN_QUOTE_CHARS and quote_score(quote, text) >= config.quote_threshold()


async def extra_sections(result: AnalysisResult, risk: Risk, allowed: list[str]) -> list[Section]:
    """Up to EXTRA_SECTIONS in-force sections from the hybrid retriever that apply to this document and that the member
    does not have yet: without them most risks have one citation, and nothing new to rest a change of view on."""
    query = f"{risk.title.en} {risk.title.bn} {risk.finding}"
    hits = await asyncio.to_thread(get_corpus().search, query, result.route.pack_ids, EXTRA_SECTIONS * 3, False)
    fresh = [s for s, _ in hits if s.citation_id not in allowed and gate_currency(s).status != "fail"]
    return fresh[:EXTRA_SECTIONS]


def _clauses(result: AnalysisResult) -> list[Clause]:
    """The contract's clauses as the members read them (pay.plain), so a member's quote is checked against the same text."""
    country = countries.by_name(result.facts.destination_country)
    return [c.model_copy(update={"text": pay.plain(c.text, country)}) for c in result.document.clauses]


def _clauses_shown(result: AnalysisResult, risk: Risk | None) -> list[Clause]:
    """The clauses at issue, and for a risk the few others closest to it, in document order of importance."""
    clauses = _clauses(result)
    by_id = {c.id: c for c in clauses}
    ids = risk.clause_ids if risk else [i for r in result.risks if r.status != "dropped" for i in r.clause_ids]
    shown = [by_id[i] for i in dict.fromkeys(ids) if i in by_id]
    if risk:
        want = set(tokenize(f"{risk.title.en} {risk.finding}"))
        others = sorted((c for c in clauses if c not in shown), key=lambda c: -len(want & set(tokenize(c.text))))
        shown += others[:EXTRA_CLAUSES]
    return shown


def _further_material(result: AnalysisResult, risk: Risk | None, extras: list[Section]) -> str:
    """What round 2 can see that round 1 could not."""
    lines: list[str] = []
    if extras:
        lines.append("FURTHER LAW (in force, retrieved for this question, not yet checked against this risk):")
        for s in extras:
            lines.append(f"[{s.citation_id}] {s.act_en}, s.{s.section} - {s.heading}\nTEXT: {_short(window(s.text, risk.finding if risk else s.heading, EXTRA_CHARS), EXTRA_CHARS)}")
    left = CLAUSE_BUDGET
    shown: list[str] = []
    for c in _clauses_shown(result, risk):
        text = _short(c.text, min(CLAUSE_CHARS, left))
        if left < 40:
            break
        shown.append(f"[{c.id}] {text}")
        left -= len(text)
    if shown:
        lines += ["CONTRACT CLAUSES:", *shown]
    return "\n".join(lines)


def _check_revision(
    first: CouncilReply, out: dict, now: dict[str, str | None], sections: dict[str, Section], clauses: dict[str, Clause], ledger_ids: set[str]
) -> tuple[str | None, ChangedBecause | None, str]:
    """(flip_basis, changed_because, why it does not count). Decided here, whatever the model said about itself."""
    moved = any(v and getattr(first, k) and v != getattr(first, k) for k, v in now.items())
    if not _declared(out):
        return ("pressure", None, "Changed its view without declaring a revision") if moved else (None, None, "")
    # the ratings decide, not the claim to have revised. All of them must be there to say so: a missing one means no
    # comparison, not no change, and that goes to the gate below
    if now and all(v and v == getattr(first, k) for k, v in now.items()):
        return None, None, ""
    cb = out.get("changed_because")
    cb = cb if isinstance(cb, dict) else {}
    cid, clause, quote = cb.get("citation_id"), cb.get("clause_id"), cb.get("quote")
    if not isinstance(quote, str) or not (isinstance(cid, str) and cid or isinstance(clause, str) and clause):
        return "pressure", None, "Gave no new section or clause, with a quote, for the change"
    clean = " ".join(quote.split())[:300]
    if isinstance(cid, str) and cid:
        if cid not in sections:  # holds exactly the sections this member may cite
            return "pressure", None, "Cited a section outside what this member may cite"
        if cid in first.citations:
            return "pressure", None, "Cited a section this member had already cited in round 1, so nothing new"
        sec = sections[cid]
        if not _quote_matches(quote, sec.text):
            return "pressure", None, "The quote was not found in the section's text"
        return "evidence", ChangedBecause(citation_id=cid, quote=clean, label=f"{sec.act_en}, s.{sec.section}", url=sec.url, verified=cid in ledger_ids), ""
    if clause not in clauses:
        return "pressure", None, "Named a clause that is not in this contract"
    if clause in first.clause_ids:
        return "pressure", None, "Relied on a clause this member had already relied on in round 1, so nothing new"
    if not _quote_matches(quote, clauses[clause].text):
        return "pressure", None, "The quote was not found in the clause's text"
    return "evidence", ChangedBecause(clause_id=clause, quote=clean, label=f"Clause {clause}"), ""


def _reply(
    p: Persona, llm: LLM, out: dict, fallback: dict, allowed: list[str], round_: int = 1, risk: Risk | None = None,
    first: CouncilReply | None = None, sections: dict[str, Section] | None = None, clauses: dict[str, Clause] | None = None,
    ledger_ids: set[str] | None = None,
) -> CouncilReply:
    citations = _cites(out, allowed)
    text = _strip_ids(str(out.get("reply") or "").strip(), allowed) or fallback["reply"]
    # round 2 never borrows from the offline stand-in: a value it made up would look like a change of view
    position = " ".join(str(out.get("position") or "").split())[:120] or (first.position if first else fallback.get("position", ""))
    # a risk has a severity and a verdict, the whole contract a stance; an unusable value in round 2 means "no comparison"
    options = {"severity": SEV, "verdict": VERDICTS} if risk else {"stance": STANCES}
    now = {k: _choice(out, k, o) or (None if round_ == 2 else fallback.get(k)) for k, o in options.items()}
    conf = out.get("confidence") if out.get("confidence") in CONFIDENCE else fallback.get("confidence", "medium")
    to = out.get("responds_to")
    basis, because, note = _check_revision(first, out, now, sections or {}, clauses or {}, ledger_ids or set()) if first else (None, None, "")
    restated = bool(first) and _declared(out) and basis is None
    if restated:  # no rating moved, so the claimed position is not a new one: round 1's stands, as for a blocked flip
        position = first.position
    if because and because.citation_id:
        citations = list(dict.fromkeys([*citations, because.citation_id]))
    return CouncilReply(
        member=p.id,
        name=p.name,
        model=model_name(llm, p.role),
        text=text[:REPLY_CHARS],
        citations=citations,
        position=position,
        confidence=conf,
        round=round_,
        revised=_declared(out) if round_ == 2 else False,
        responds_to=to if round_ == 2 and isinstance(to, str) and to in BY_ID and to != p.id else None,
        **now,
        clause_ids=[c for c in str_items(out.get("clause_ids")) if c in (clauses or {})],
        flip_basis=basis,
        changed_because=because,
        flip_note=note,
        restated=restated,
    )


async def ask(
    llm: LLM, result: AnalysisResult, p: Persona, message: str, risk: Risk | None, history: list[ChatTurn], language: str = "en"
) -> CouncilReply:
    context, allowed = build_context(result, risk, p)
    convo = _history(history)
    user = f"CONTEXT:\n{context}\n\n" + (f"CONVERSATION SO FAR:\n{convo}\n\n" if convo else "") + f"USER'S LATEST MESSAGE: {message}"
    fallback = _fake_reply(p, result, risk, allowed, language)
    out = await llm.json(
        role=p.role,
        system=CHAT_SYSTEM.format(personality=p.personality(), language=LANGUAGE[language], **_rating_slots(risk)),
        user=user,
        task="council_chat",
        agent=f"LLM Council · {p.name}",
        fake=lambda: fallback,
        temperature=0.7,
        max_tokens=700,
    )
    return _reply(p, llm, out, fallback, allowed, risk=risk, clauses={c.id: c for c in _clauses(result)})


async def chat(
    llm: LLM, result: AnalysisResult, message: str, member_ids: list[str], risk: Risk | None, history: list[ChatTurn], language: str = "en"
) -> list[CouncilReply]:
    chosen = [p for p in PERSONAS if p.id in member_ids]
    return list(await asyncio.gather(*(ask(llm, result, p, message, risk, history, language) for p in chosen)))


# ------------------------------------------------------------------ deliberation (round 2 + ruling)


def _answers(replies: list[CouncilReply], exclude: str | None = None) -> str:
    out = []
    for r in replies:
        if r.member == exclude or r.member not in BY_ID:
            continue
        # a revision that did not count: the Chief Justice must not read the claimed position as the member's own
        head = " (claimed a revision that did not count)" if r.flip_basis == "pressure" else f" Position: {r.position}." if r.position else ""
        out.append(f"{BY_ID[r.member].name} ({r.member}):{head} {r.text[:900]}")
    return "\n".join(out)


REBUT_TARGET = {"happy": "gloomy", "proud": "happy", "gloomy": "happy"}


def _notch(severity: str | None) -> str | None:
    """One step up the scale; from the top, one step down, so a claimed move is always a real move."""
    if severity is None:
        return None
    i = SEV.index(severity)
    return SEV[i + 1 if i < len(SEV) - 1 else i - 1]


def _fake_rebuttal(
    p: Persona, result: AnalysisResult, risk: Risk | None, allowed: list[str], language: str, mine: CouncilReply | None, extras: list[Section]
) -> dict:
    """Offline stand-in, and it walks every path through the gate on a risk: Sunny moves on a section it had not cited,
    Regal on the contract's own words (on an Adversary risk, so most risks still show a member keeping its view), and
    Grey claims a move with nothing new behind it."""
    r = _focus(result, risk)
    action_en = r.action.en if r else "Keep a copy of the contract."
    action_bn = r.action.bn if r else "চুক্তির একটি কপি নিজের কাছে রাখুন।"
    text = {
        "en": {
            "happy": f"Grey is right that this would hurt if signed as it is, but it is not hopeless: {action_en} I keep my view that it can be fixed.",
            "proud": "Sunny is too relaxed about timing. The statute is not optional: the term must change before signing, not after. My position stands.",
            "gloomy": "Sunny's fix is fine on paper, but a worker abroad has little leverage once he arrives. Get the change in writing first. I keep my view.",
        },
        "bn": {
            "happy": f"গ্রে ঠিক বলেছেন, এভাবে সই করলে ক্ষতি হবে। তবে উপায় আছে: {action_bn} আমি মনে করি এটা ঠিক করা যায়।",
            "proud": "সানি সময়ের ব্যাপারে একটু বেশি নিশ্চিন্ত। আইন বাধ্যতামূলক: সই করার আগেই শর্ত বদলাতে হবে, পরে নয়। আমার মত একই আছে।",
            "gloomy": "সানির সমাধান কাগজে ভালো, কিন্তু বিদেশে পৌঁছানোর পর কর্মীর দর-কষাকষির ক্ষমতা কমে যায়। আগে লিখিতভাবে বদল নিন।",
        },
    }[language][p.id]
    first = _fake_reply(p, result, risk, allowed, language)
    view = {k: (getattr(mine, k) if mine else None) or first.get(k) for k in ("severity", "verdict", "stance")}
    out = {
        "position": mine.position if mine else first["position"],
        "reply": text,
        "revised": False,
        "responds_to": REBUT_TARGET[p.id],
        "confidence": first["confidence"],
        "citations": allowed[:1],
        **view,
    }
    unused = [c for c in allowed if not mine or c not in mine.citations]
    sections = {**_sections(result, allowed), **{s.citation_id: s for s in extras}}
    clause = next((c for c in _clauses_shown(result, risk) if not mine or c.id not in mine.clause_ids), None) if risk else None
    if risk and p.id == "proud" and risk.origin == "adversary" and clause:
        moved = {"en": "The clause itself goes further than I first allowed for.", "bn": "শর্তটি নিজেই আমার প্রথম ধারণার চেয়ে বেশি দূর যায়।"}[language]
        position = {"en": "Revised: the clause's own words change my rating", "bn": "মত বদলেছি: শর্তের ভাষাই আমার মূল্যায়ন বদলায়"}[language]
        out |= {
            "reply": moved, "position": position, "revised": True, "severity": _notch(out["severity"]),
            "changed_because": {"clause_id": clause.id, "quote": " ".join(clause.text.split()[:8])},
        }
    elif risk and p.id == "happy" and unused and unused[0] in sections:
        moved = {"en": "I had not read this section first time: it changes my rating.", "bn": "এই ধারাটি আগে পড়িনি: এটি আমার মূল্যায়ন বদলে দেয়।"}[language]
        position = {"en": "Revised: this section changes my rating", "bn": "মত বদলেছি: এই ধারায় আমার মূল্যায়ন বদলায়"}[language]
        out |= {
            "reply": moved, "position": position, "revised": True, "citations": unused[:1], "severity": _notch(out["severity"]),
            "changed_because": {"citation_id": unused[0], "quote": _fake_quote(sections[unused[0]])},
        }
    elif risk and p.id == "gloomy":
        moved = {"en": "My colleagues are all so sure of themselves. I suppose I should move too.", "bn": "সহকর্মীরা সবাই খুব নিশ্চিত। হয়তো আমারও মত বদলানো উচিত।"}[language]
        position = {"en": "Perhaps my colleagues are right after all", "bn": "হয়তো সহকর্মীরাই ঠিক"}[language]
        out |= {"reply": moved, "position": position, "revised": True, "severity": _notch(out["severity"])}
    return out


async def rebut(
    llm: LLM, result: AnalysisResult, p: Persona, message: str, risk: Risk | None, replies: list[CouncilReply], language: str,
    extras: list[Section] | None = None,
) -> CouncilReply:
    context, ledger_allowed = build_context(result, risk, p, excerpts=True)
    if extras is None:
        extras = await extra_sections(result, risk, ledger_allowed) if risk else []
    allowed = [*ledger_allowed, *(s.citation_id for s in extras if s.citation_id not in ledger_allowed)]
    further = _further_material(result, risk, extras)
    context = f"{context}\n\n{further}" if further else context
    mine = next((r for r in replies if r.member == p.id), None)
    own = f"YOUR FIRST ANSWER:{(' Position: ' + mine.position + '.') if mine and mine.position else ''} {mine.text if mine else '(none)'}\n"
    if mine and mine.severity:
        own += f"YOUR FIRST SEVERITY: {mine.severity}\n"
    own += f"YOU CITED: {', '.join(mine.citations) if mine and mine.citations else 'nothing'}\n"
    own += f"YOU RELIED ON CLAUSES: {', '.join(mine.clause_ids) if mine and mine.clause_ids else 'none'}\n\n"
    user = (
        f"CONTEXT:\n{context}\n\nUSER'S QUESTION: {message}\n\n{own}"
        f"COLLEAGUES' ANSWERS:\n{_answers(replies, exclude=p.id)}"
    )
    fallback = _fake_rebuttal(p, result, risk, allowed, language, mine, extras)
    out = await llm.json(
        role=p.role,
        system=REBUTTAL_SYSTEM.format(personality=p.personality(), language=LANGUAGE[language], **_rating_slots(risk)),
        user=user,
        task="council_rebuttal",
        agent=f"LLM Council · {p.name}",
        fake=lambda: fallback,
        temperature=0.6,
        max_tokens=600,
    )
    sections = {**_sections(result, allowed), **{s.citation_id: s for s in extras}}
    clauses = {c.id: c for c in _clauses(result)}
    return _reply(p, llm, out, fallback, allowed, round_=2, risk=risk, first=mine, sections=sections, clauses=clauses, ledger_ids=set(ledger_allowed))


def _counted(first: CouncilReply, second: CouncilReply) -> CouncilVote:
    """What a member's vote counts as: round 1 stands unless the change of view passed the gate."""
    stands = second.flip_basis == "pressure"
    view = {k: getattr(first, k) if stands or getattr(second, k) is None else getattr(second, k) for k in ("severity", "verdict", "stance")}
    return CouncilVote(member=second.member, position=first.position if stands else second.position, flip_basis=second.flip_basis, **view)


def _votes_block(votes: list[CouncilVote], rebuttals: list[CouncilReply]) -> str:
    """Tells the Chief Justice what counts, which revisions counted and which did not, and why."""
    counted, revisions = [], []
    for v, r in zip(votes, rebuttals):
        who = f"{BY_ID[v.member].name} ({v.member})"
        view = "".join(f"; {k} {getattr(v, k)}" for k in ("severity", "verdict", "stance") if getattr(v, k))
        counted.append(f"{who}: {v.position}{view}")
        if v.flip_basis == "evidence" and r.changed_because:
            cb = r.changed_because
            source = cb.citation_id or f"contract clause {cb.clause_id}"
            caveat = "" if cb.verified else " That section was retrieved for this question and has not been checked against this risk: weigh it yourself."
            revisions.append(f'{who} revised, and it COUNTS: it rests on {source}, new to this member, and this quote matches the text: "{cb.quote}".{caveat}')
        elif v.flip_basis == "pressure":
            revisions.append(f"{who} claimed a change of view that does NOT count, so round 1 stands. Why: {r.flip_note}.")
    return "COUNTED POSITIONS:\n" + "\n".join(counted) + "\n\nREVISIONS:\n" + ("\n".join(revisions) or "No member changed their view.")


def _fake_ruling(result: AnalysisResult, risk: Risk | None, final: list[CouncilVote], allowed: list[str], language: str) -> dict:
    r = _focus(result, risk)
    # offline stand-in: the members differ in tone, not in substance, unless the bench itself recorded a dissent
    positions = {x.position for x in final if x.position}
    agreement = "majority" if (r and r.bench and r.bench.dissent) or len(positions) > 1 else "unanimous"
    if language == "bn":
        consensus = (
            f"কাউন্সিল একমত যে \"{r.title.bn}\" একটি বাস্তব ঝুঁকি এবং এই শর্তে সই করার আগে তা বদলানো দরকার।"
            if r
            else "কাউন্সিল একমত যে যাচাইয়ের পর কোনো ঝুঁকি টেকেনি।"
        )
        disagreement = {"point": "সমস্যাটি কত জরুরি, আর সই করার পরে ঠিক করা যায় কিনা", "members": ["happy"]}
        next_step = r.action.bn if r else "চুক্তির একটি কপি নিজের কাছে রাখুন।"
    else:
        consensus = (
            f"The council agrees that \"{r.title.en}\" is a real risk and that the term must change before the contract is signed."
            if r
            else "The council agrees that no risk survived verification."
        )
        disagreement = {"point": "How urgent the fix is, and whether it can wait until after arrival", "members": ["happy"]}
        next_step = r.action.en if r else "Keep a signed copy of the contract."
    return {
        "agreement": agreement,
        "consensus": consensus,
        "disagreements": [disagreement] if r and agreement != "unanimous" else [],
        "next_step": next_step,
        "citations": allowed[:1],
    }


async def deliberate(
    llm: LLM,
    result: AnalysisResult,
    message: str,
    replies: list[CouncilReply],
    risk: Risk | None,
    history: list[ChatTurn],
    language: str = "en",
) -> tuple[list[CouncilReply], CouncilRuling]:
    """Round 2: members answer each other; then the Chief Justice writes the ruling."""
    # the first answers come back from the browser: no longer than the ones we sent, or they would fill the prompts
    first = [r.model_copy(update={"text": r.text[:REPLY_CHARS], "position": r.position[:120], "citations": r.citations[:20], "clause_ids": r.clause_ids[:20]})
             for r in replies if r.member in BY_ID]
    chosen = [p for p in PERSONAS if any(r.member == p.id for r in first)]
    extras = await extra_sections(result, risk, build_context(result, risk, None)[1]) if risk else []
    rebuttals = list(await asyncio.gather(*(rebut(llm, result, p, message, risk, first, language, extras) for p in chosen)))
    votes = [_counted(next(f for f in first if f.member == r.member), r) for r in rebuttals]

    context, allowed = build_context(result, risk, None)
    convo = _history(history)
    user = (
        f"CONTEXT:\n{context}\n\n"
        + (f"EARLIER CONVERSATION:\n{convo}\n\n" if convo else "")
        + f"USER'S QUESTION: {message}\n\nROUND 1 (first answers):\n{_answers(first)}\n\n"
        + f"ROUND 2 (responses to each other):\n{_answers(rebuttals)}\n\n"
        + _votes_block(votes, rebuttals)
    )
    fallback = _fake_ruling(result, risk, votes, allowed, language)
    out = await llm.json(
        role="chairman",
        system=RULING_SYSTEM.format(language=LANGUAGE[language]),
        user=user,
        task="council_ruling",
        agent="LLM Council · Chief Justice",
        fake=lambda: fallback,
        temperature=0.3,
        max_tokens=700,
    )
    agreement = out.get("agreement") if out.get("agreement") in ("unanimous", "majority", "split") else fallback["agreement"]
    disagreements = []
    for d in out.get("disagreements") or [] if isinstance(out.get("disagreements"), list) else []:
        if isinstance(d, dict) and str(d.get("point") or "").strip():
            ms = [m for m in str_items(d.get("members")) if m in BY_ID]
            disagreements.append(CouncilDisagreement(point=_strip_ids(str(d["point"]), allowed)[:300], members=ms))
    if agreement == "unanimous":
        disagreements = []
    ruling = CouncilRuling(
        agreement=agreement,
        consensus=_strip_ids(str(out.get("consensus") or ""), allowed)[:800] or fallback["consensus"],
        disagreements=disagreements[:3],
        next_step=_strip_ids(str(out.get("next_step") or ""), allowed)[:400] or fallback["next_step"],
        citations=_cites(out, allowed),
        model=model_name(llm, "chairman"),
        votes=votes,
    )
    return rebuttals, ruling

