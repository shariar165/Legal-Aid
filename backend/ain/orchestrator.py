"""Orchestrator: runs the agent graph for one document and streams a trace.

    Ingestion -> PII Shield -> Jurisdiction Router
        -> [Risk Analyst (text rules) || Adversarial Counsel || Wage Calculator (waits for human salary check)]
        -> Risk Analyst (fact rules) -> Citation Verifier (+ Virtual Bench) -> Critic -> Memo Drafter

Every step emits TraceEvents onto the job, which the API streams to the UI over SSE.
"""

from __future__ import annotations

import asyncio
import re
import threading
import time
import uuid
import weakref
from dataclasses import dataclass, field

from ain import auth, companies, config, countries, law_alerts, naming, vault
from ain.agents import ablation, adversary, calculator, critic, drafter, ingestion, pay, policy_check, risk_analyst, router, verifier
from ain.agents import ledger as ledger_mod  # `ledger` is the citation ledger inside _run
from ain.agents.pii import redact
from ain.llm import LLM, LLMError
from ain.models import (
    AnalysisResult, Claim, FourLedgers, OcrCheck, OutboundCall, PackDecision, PrivacyReceipt, Promises, Redaction, Risk, RouteDecision, Stats,
    TraceEvent, Verification,
)
from ain.retrieval import CorpusOverlay, get_corpus

CONFIRM_TIMEOUT_S = 600.0

# the `document` event (spec 34.7): the Case Room draws the contract as the models saw it, so it is capped to stay small
DOC_CLAUSE_CHARS = 320
DOC_CLAUSES_MAX = 80


def clip_clause(text: str, limit: int = DOC_CLAUSE_CHARS) -> str:
    """A clause for the Case Room: at most `limit` chars, cut after a whole word and closed with "…". A placeholder
    ("[NAME_1]") has no space in it, so it is never split."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if not text[limit - 1].isspace() and re.search(r"\s", cut):
        cut = re.sub(r"\S+$", "", cut)
    return cut.rstrip().rstrip(",;:") + "…"

# Procedural facts the citizen cards rely on (deadline / what to do). They are claims like any
# other and must pass the same gates before they are shown.
PROCEDURAL = {
    "bd_migration": [
        ("BD-OEMA-2013-s20", "Under OEMA 2013 s.20, the Bureau (BMET) issues emigration clearance to each registered worker, after migration formalities are completed, on an electronic card carrying biometric and migration data.", "বহির্গমন ছাড়পত্র প্রদান করিবে"),
        ("BD-OEMA-2013-s22", "Under OEMA 2013 s.22(3), the recruiting agent must send a copy of the employment contract to the Bureau and to the Bangladesh Mission abroad.", "চুক্তির অনুলিপি ব্যুরো এবং বিদেশে অবস্থিত বাংলাদেশ মিশন বা দূতাবাসে প্রেরণ করিবেন"),
    ]
}


# Bangla names for the agents in the live stream (spec 29 step 4.1): a fixed map, never the model's words. An event's
# agent may carry a seat after " · " ("Virtual Bench · Sunny"); the label is looked up on the part before it.
AGENT_BN = {
    "Ingestion": "নথি পড়া",
    "PII Shield": "ব্যক্তিগত তথ্য সুরক্ষা",
    "Jurisdiction Router": "প্রযোজ্য আইন নির্বাচন",
    "Wage Calculator": "মজুরির হিসাব",
    "Risk Analyst": "ঝুঁকি বিশ্লেষণ",
    "Adversarial Counsel": "বিপক্ষের আইনজীবী",
    "Policy Check": "নীতিমালা যাচাই",
    "Citation Verifier": "আইনি সূত্র যাচাই",
    "Virtual Bench": "ভার্চুয়াল বেঞ্চ",
    "LLM Council": "এলএলএম কাউন্সিল",
    "Critic": "পুনর্যাচাই",
    "Memo Drafter": "মেমো লেখা",
    "Four Ledgers": "চার খাতা",
    "Ablation": "সাধারণ চ্যাটবটের সঙ্গে তুলনা",
}


def agent_bn(agent: str | None) -> str | None:
    return AGENT_BN.get(agent.split(" · ")[0]) if agent else None


_notices: set[asyncio.Task] = set()


@dataclass
class Job:
    id: str
    name: str
    t0: float = field(default_factory=time.time)
    status: str = "running"  # running | waiting | done | error
    events: list[TraceEvent] = field(default_factory=list)
    result: AnalysisResult | None = None
    error: str | None = None
    error_code: str | None = None  # stable, for the UI's message (spec 29 step 1.4): see _error_code
    confirmed_salary: float | None = None
    task: asyncio.Task | None = None  # the run itself: deleting the analysis stops it
    _confirm: asyncio.Event = field(default_factory=asyncio.Event)
    _changed: asyncio.Condition = field(default_factory=asyncio.Condition)

    def emit(self, ev: TraceEvent) -> None:
        ev.t = round(time.time() - self.t0, 2)
        if ev.agent and "agent_bn" not in ev.data and agent_bn(ev.agent):
            ev.data["agent_bn"] = agent_bn(ev.agent)
        self.events.append(ev)
        t = asyncio.get_event_loop().create_task(self._notify())
        _notices.add(t)  # the loop keeps only a weak reference to a task
        t.add_done_callback(_notices.discard)

    async def _notify(self) -> None:
        async with self._changed:
            self._changed.notify_all()

    def say(self, type_: str, agent: str | None = None, message: str = "", **data) -> None:
        self.emit(TraceEvent(t=0, type=type_, agent=agent, message=message, data=data))

    def confirm(self, value: float) -> None:
        self.confirmed_salary = value
        self._confirm.set()

    async def wait_confirm(self, timeout: float) -> bool:
        try:
            await asyncio.wait_for(self._confirm.wait(), timeout)
            return True
        except asyncio.TimeoutError:
            return False

    async def stream(self, start: int = 0):
        i = start
        while True:
            while i < len(self.events):
                yield i, self.events[i]
                i += 1
            if self.status in ("done", "error"):
                return
            async with self._changed:
                try:
                    await asyncio.wait_for(self._changed.wait(), 15)
                except asyncio.TimeoutError:
                    yield i, None  # keep-alive


JOBS: dict[str, Job] = {}
KEEP_FINISHED = 30  # finished runs kept in memory for their event stream; the results of older ones are read from disk


def _risk_found(job: Job, agent: str, r: Risk) -> None:
    # enough to draw a risk card before verification ends (spec 29 step 4.1)
    job.say("risk_found", agent, r.title.en, risk_id=r.id, severity=r.severity, origin=r.origin, clause_ids=r.clause_ids,
            title_bn=r.title.bn, citizen_line=r.citizen_line.model_dump(), category=r.category)


def _claims_queued(job: Job, corpus, claims: list[Claim]) -> None:
    """The claims about to go through the gates, so the Case Room can draw a row for each before its verdict
    (spec 34.7). The label is the corpus's own short name; a citation the corpus lacks shows its id."""
    if not claims:
        return
    items = []
    for c in claims:
        sec = corpus.get(c.citation_id)
        items.append({"claim_id": c.id, "risk_id": c.risk_id, "citation_id": c.citation_id, "label": naming.short_label(sec).en if sec else c.citation_id})
    job.say("claims_queued", "Citation Verifier", f"{len(items)} legal claims queued for the 4 gates", claims=items)


def new_job(name: str) -> Job:
    ended = [j.id for j in list(JOBS.values()) if j.status in ("done", "error")]  # oldest first
    for job_id in ended[: max(0, len(ended) - KEEP_FINISHED + 1)]:
        JOBS.pop(job_id, None)
    job = Job(id=uuid.uuid4().hex[:12], name=name)
    JOBS[job.id] = job
    return job


def running_jobs() -> int:
    """Runs at work now. One that waits for a person to confirm the salary costs nothing and is not counted."""
    return sum(j.status == "running" for j in list(JOBS.values()))


async def run_pipeline(
    job: Job, data: bytes, filename: str, source_kind: str | None = None, llm_mode: str | None = None,
    confirm_timeout: float = CONFIRM_TIMEOUT_S, llm: LLM | None = None, destination: str | None = None,
    policy: tuple[bytes, str] | None = None, promises: Promises | None = None, ocr_lines: list[ingestion.OcrLine] | None = None,
    compare: bool = False,
) -> AnalysisResult:
    """`compare` also runs the plain-chatbot comparison before the job is done, so a sample shows it at once (spec 29
    step 5.4); `ocr_lines` is a photo already read on the device (browser OCR, spec 28), sent instead of the photo;
    `destination` is the country the user picked when the document does not name one clearly;
    `policy` is the employer's own policy or handbook as (file bytes, file name), checked against the contract;
    `promises` is what the worker says they were told (Four Ledgers, only when `ledger.enabled` is on)."""
    try:
        return await _run(job, data, filename, source_kind, llm_mode, confirm_timeout, llm, destination, policy, promises, ocr_lines, compare)
    except Exception as e:  # surfaced to the UI; the trace keeps what happened before
        job.status = "error"
        # a message written for the user is shown as is; anything else keeps its type for debugging
        job.error = str(e) if isinstance(e, ingestion.Unreadable) else f"{type(e).__name__}: {e}"
        job.error_code = _error_code(e)
        job.say("error", None, job.error, code=job.error_code)
        raise


def _error_code(e: Exception) -> str:
    """What the UI can say about a failed run: the file's own code (locked, a scan, no text, no photo reading on this
    server…), `busy` for the models (quota, timeout), else `failed`."""
    if isinstance(e, ingestion.Unreadable):
        return e.code
    if isinstance(e, (LLMError, TimeoutError)):  # asyncio.TimeoutError is TimeoutError since Python 3.11
        return "busy"
    return "failed"


async def _run(
    job: Job, data: bytes, filename: str, source_kind: str | None, llm_mode: str | None, confirm_timeout: float, llm: LLM | None,
    destination: str | None, policy: tuple[bytes, str] | None, promises: Promises | None = None,
    ocr_lines: list[ingestion.OcrLine] | None = None, compare: bool = False,
) -> AnalysisResult:
    t_start = time.time()
    ledger_on = config.ledger_enabled()
    promises = promises if ledger_on else None

    def on_call(call: OutboundCall) -> None:
        job.say("llm_call", call.agent, f"{call.provider}/{call.model}" + (" (cached)" if call.cached else ""), role=call.role, chars=call.chars, cached=call.cached,
                # where its time went (spec 34.1): scripts/run_timing.py reads these
                task=call.task, provider=call.provider, model=call.model, fallback=call.fallback, recorded=call.recorded, wait_s=call.wait_s, http_s=call.http_s, failover_s=call.failover_s,
                prompt_tokens=call.prompt_tokens, completion_tokens=call.completion_tokens, remaining_tokens=call.remaining_tokens)

    if llm is None:
        llm = LLM(mode=llm_mode, on_call=on_call, on_event=job.say)
    else:
        llm._on_call, llm._on_event = on_call, job.say
    corpus = get_corpus()
    job.say("start", None, f"Analysing {filename}", llm_mode=llm.mode, filename=filename, corpus_sections=len(corpus.sections))

    # 1. ingestion -----------------------------------------------------------------
    job.say("agent_start", "Ingestion", "Reading the document")
    doc, facts, ex = await asyncio.to_thread(ingestion.build_document, data, filename, source_kind, ocr_lines)
    job.say("agent_done", "Ingestion", f"{len(doc.clauses)} clauses" + (f", OCR confidence {doc.ocr_confidence:.0%}" if doc.ocr_confidence is not None else "")
            + (" (photo read on the device)" if doc.ocr_engine == "tesseract" else ""), clauses=len(doc.clauses), ocr=doc.ocr_used, ocr_engine=doc.ocr_engine)
    job.say("step", None, "read", step="read")

    # 2. PII shield ----------------------------------------------------------------
    job.say("agent_start", "PII Shield", "Hiding personal identifiers")
    red = redact(doc.text)
    mapping, names = red.mapping, red.names
    privacy = red.receipt()
    privacy.image_left_device = False

    def red_text(t: str) -> str:
        return redact(t, mapping, names).text

    def plain(t: str) -> str:  # "RO 20.000" as "RO 20", for a model; the reader keeps the original
        return pay.plain(t, countries.by_name(destination) or countries.by_name(facts.destination_country))

    def model_text(t: str) -> str:
        return plain(red_text(t))

    job.say("agent_done", "PII Shield", f"{len(red.redactions)} identifiers redacted", counts=privacy.counts)
    # the contract as the models see it (spec 34.7): redacted text only, as result.document serves it later
    job.say("document", "PII Shield", f"{len(doc.clauses)} clauses, as the models see them",
            clauses=[{"id": c.id, "text": clip_clause(red_text(c.text))} for c in doc.clauses[:DOC_CLAUSES_MAX]],
            truncated=len(doc.clauses) > DOC_CLAUSES_MAX, identifiers=len(red.redactions))

    # 2b. the employer's own policy: read and redacted exactly like the contract (same placeholders)
    policy_doc, policy_secs = None, []
    if policy:
        try:
            pdoc, _, _ = await asyncio.to_thread(ingestion.build_document, policy[0], policy[1], None)
        except ingestion.Unreadable as e:  # the contract was read: say which of the two files is the problem
            raise ingestion.Unreadable(f"The employer's policy: {e}", e.code) from e
        pred = redact(pdoc.text, mapping, names)
        mapping, names = pred.mapping, pred.names  # red_text() reads these, so placeholders stay the same across both documents
        privacy.redactions += pred.redactions
        for r in pred.redactions:
            privacy.counts[r.kind] = privacy.counts.get(r.kind, 0) + 1
        policy_doc = pdoc.model_copy(update={"text": pred.text, "clauses": [c.model_copy(update={"text": red_text(c.text)}) for c in pdoc.clauses]})
        policy_secs = policy_check.sections_from_clauses(policy_doc.clauses, policy[1], "uploaded by the user")
        job.say("agent_done", "PII Shield", f"Employer policy: {len(policy_doc.clauses)} clauses, {len(pred.redactions)} identifiers redacted")
    # 2c. the worker's own note on what they were told: same shield, same placeholders; the raw note is not kept
    if promises is not None and promises.note:
        nred = redact(promises.note, mapping, names)
        mapping = nred.mapping
        _add_redactions(privacy, nred.redactions)
        promises = promises.model_copy(update={"note": nred.text})
        job.say("agent_done", "PII Shield", f"Promise note: {len(nred.redactions)} identifiers redacted")
    job.say("step", None, "redact", step="redact")

    # 3. routing -------------------------------------------------------------------
    job.say("agent_start", "Jurisdiction Router", "Choosing the applicable law")
    facts = await router.refine_facts(llm, facts, plain(red.text))
    if picked := countries.by_name(destination):  # the user's choice beats detection
        facts.destination_country = picked.name["en"]
    route = router.decide(facts, doc.text.lower())
    if policy_secs:
        # both sides in the same form, or "RO 20" against "RO 20.000" would look like a contradiction
        policy_secs = [s.model_copy(update={"text": plain(s.text)}) for s in policy_secs]
        route.packs.append(PackDecision(pack=policy_check.POLICY_PACK, label=policy_check.POLICY_LABEL, reason="The user added the employer's own policy; the contract is checked against what it promises."))
        corpus = CorpusOverlay(corpus, policy_secs)  # the policy's clauses become citable for this job only
    # a named employer whose own published policy is in the corpus (corpus/companies.yaml)
    company = companies.detect(doc.text)
    company_secs = [s for s in corpus.sections if company and company.pack in s.packs]
    if company_secs:
        route.packs.append(PackDecision(pack=company.pack, label=company.label, reason=f"The contract names {company.name}; the company's own published policy is checked against the contract."))
    job.say("agent_done", "Jurisdiction Router", ", ".join(p.label for p in route.packs), packs=[p.pack for p in route.packs], excluded=[p.model_dump() for p in route.excluded])

    # human-in-the-loop: a blurry salary must be confirmed before the wage maths runs
    need_confirm = doc.ocr_used and facts.salary_amount is not None and facts.salary_confidence < config.ocr_confirm_floor(doc.ocr_engine)

    async def wage_task():
        salary, confirmed = facts.salary_amount, False
        if need_confirm:
            check = OcrCheck(currency=facts.salary_currency or "", value=naming.amount(facts.salary_amount), confidence=facts.salary_confidence)
            job.status = "waiting"
            job.say("ocr_check", "Wage Calculator", "Please confirm the salary read from the photo", **check.model_dump())
            if await job.wait_confirm(confirm_timeout):
                salary, confirmed = job.confirmed_salary, True
            job.status = "running"
        job.say("agent_start", "Wage Calculator", "Computing take-home pay")
        w = calculator.compute(facts, route, salary, confirmed)
        if w:
            job.say("agent_done", "Wage Calculator", f"In hand {w.currency} {naming.amount(w.net)} of {naming.amount(w.promised)} ({w.pct_deducted}% deducted)", **w.model_dump(include={"net", "pct_deducted", "below_minimum", "over_cap", "currency"}))
        else:
            job.say("agent_done", "Wage Calculator", "No salary terms to compute")
        return w

    # 4. parallel analysis ------------------------------------------------------------
    job.say("agent_start", "Risk Analyst", "Running the playbook")
    job.say("agent_start", "Adversarial Counsel", "Looking for what the playbook missed")
    text_task = asyncio.create_task(risk_analyst.run_text_rules(llm, doc.clauses, route, model_text, start=1))
    wage_t = asyncio.create_task(wage_task())
    try:
        text_risks, text_claims = await text_task
    except BaseException:  # it may still be waiting for the salary, and would set a failed job back to "running"
        wage_t.cancel()
        raise
    for r in text_risks:
        _risk_found(job, "Risk Analyst", r)
    # the Adversary starts once the calculator has run, so it knows the wage risks too: the calculator is deterministic
    # and quick (it waits only for a person confirming a blurry salary), and without them the Adversary raised a
    # deduction it could not see as a new risk
    wage = await wage_t
    fact_risks, fact_claims = risk_analyst.run_fact_rules(facts, wage, doc.clauses, route, start=len(text_risks) + 1, promises=promises)
    for r in fact_risks:
        _risk_found(job, "Risk Analyst", r)
    job.say("agent_done", "Risk Analyst", f"{len(text_risks) + len(fact_risks)} playbook risks")
    proc_claims = [
        Claim(id=f"P{i + 1}", risk_id="P", proposition=prop, citation_id=cid, quote=q, origin="drafter")
        for pack, items in PROCEDURAL.items() if pack in route.pack_ids for i, (cid, prop, q) in enumerate(items)
    ]

    def on_verified(v: Verification) -> None:
        kind = {"verified": "claim_verified", "partial": "claim_partial", "dropped": "claim_dropped"}[v.verdict]
        job.say(kind, "Citation Verifier", f"{v.claim.citation_id}: {v.verdict}", claim_id=v.claim.id, risk_id=v.claim.risk_id, citation_id=v.claim.citation_id, gates={g.gate: g.status for g in v.gates})
        if v.bench:
            b = v.bench
            verdict = "split, no majority" if b.agreement == "split" else f"{b.vote} {b.majority_verdict}"
            msg = f"{verdict}, severity {b.severity_range or b.majority_severity}" + (f" · human review: {b.review_reason}" if b.human_review else "")
            msg += " · same family (fallback): " + " & ".join(b.same_family) if b.same_family else ""
            job.say("bench_ruling", "Virtual Bench", msg, claim_id=v.claim.id, human_review=b.human_review, same_family=b.same_family)

    # 5a. with pipeline.overlap_verify, the playbook's claims go through the gates while the Adversary works (spec 29
    # step 4.2). The Adversary runs on the `reasoner` model and the gates on `judge` and the bench, so they draw on
    # separate per-model budgets. Each claim's prompts are the same, so no cache key moves; both join before the Critic.
    early = early_proc = None
    if config.overlap_verify():
        job.say("agent_start", "Citation Verifier", f"Checking the playbook's {len(text_claims) + len(fact_claims)} legal claims through 4 gates while the Adversary works"
                + (f", and {len(proc_claims)} procedural facts" if proc_claims else ""), claims=len(text_claims) + len(fact_claims))
        _claims_queued(job, corpus, text_claims + fact_claims)
        early = asyncio.create_task(verifier.verify_all(llm, corpus, route, text_risks + fact_risks, text_claims + fact_claims, on_result=on_verified))
        early_proc = asyncio.create_task(verifier.verify_all(llm, corpus, route, [], proc_claims))
    review_cut = policy_missed = False  # what the run had to go on without: the result says so (drafter.unfinished)

    def adversary_event(ev: TraceEvent) -> None:
        nonlocal review_cut
        review_cut = review_cut or bool(ev.data.get("skipped"))
        job.emit(ev)

    async def compare_policy(sections, of: str, **kw) -> tuple[list[Risk], list[Claim]]:
        nonlocal policy_missed
        try:
            found, their_claims = await policy_check.run(llm, doc.clauses, sections, model_text, **kw)
        except LLMError as e:  # a policy too long for every model, or an answer nobody can use: the contract's own review stands
            policy_missed = True
            job.say("agent_done", "Policy Check", f"Not compared with {of}: {str(e)[:160]}", skipped=True)
            return [], []
        for r in found:
            _risk_found(job, "Policy Check", r)
        job.say("agent_done", "Policy Check", f"{len(found)} contradiction(s) with {of}")
        return found, their_claims

    try:
        adv_risks, adv_claims, rejected = await adversary.run(
            llm, corpus, doc.clauses, facts, route, text_risks + fact_risks, model_text, doc.text, start=100, emit=adversary_event
        )
        # renumber adversary risks to follow the playbook ones
        n = len(text_risks) + len(fact_risks)
        for r in adv_risks:
            n += 1
            old = r.id
            r.id = f"R{n}"
            r.claim_ids = [cid.replace(f"{old}.", f"{r.id}.", 1) for cid in r.claim_ids]
            for c in adv_claims:
                if c.risk_id == old:
                    c.risk_id = r.id
                    c.id = c.id.replace(f"{old}.", f"{r.id}.", 1)
            _risk_found(job, "Adversarial Counsel", r)
        for rj in rejected:
            # a readable name for the Case Room: the corpus's own when it holds the id, else read from the id itself
            sec = corpus.get(rj["citation_id"])
            name = naming.short_label(sec) if sec else naming.id_label(rj["citation_id"])
            job.say("citation_rejected", "Adversarial Counsel", f"{rj['citation_id']}: {rj['reason']}", **rj,
                    label=name.en if name else rj["citation_id"])
        job.say("agent_done", "Adversarial Counsel", f"{len(adv_risks)} additional risks")

        pol_risks, pol_claims = [], []
        if policy_secs:
            job.say("agent_start", "Policy Check", "Comparing the contract with the employer's own policy")
            pol_risks, pol_claims = await compare_policy(policy_secs, "the employer's policy", start=n + 1, source_label="own policy (uploaded)")
        if company_secs:
            job.say("agent_start", "Policy Check", f"Comparing the contract with {company.name}'s published policy")
            co_risks, co_claims = await compare_policy(company_secs, f"{company.name}'s published policy", start=n + 1 + len(pol_risks), source_label=company.source_label)
            pol_risks, pol_claims = pol_risks + co_risks, pol_claims + co_claims
    except BaseException:
        for t in (early, early_proc):
            if t is not None:
                t.cancel()
        raise
    job.say("step", None, "match", step="match")

    risks = text_risks + fact_risks + adv_risks + pol_risks
    claims: list[Claim] = text_claims + fact_claims + adv_claims + pol_claims

    # 5. verification ----------------------------------------------------------------
    if early is None:
        job.say("agent_start", "Citation Verifier", f"Checking {len(claims)} legal claims through 4 gates" + (f", and {len(proc_claims)} procedural facts" if proc_claims else ""), claims=len(claims))  # claims with a claim_* event each (the procedural ones send none)
        _claims_queued(job, corpus, claims)
        ledger = await verifier.verify_all(llm, corpus, route, risks, claims, on_result=on_verified)
        proc_ledger = await verifier.verify_all(llm, corpus, route, [], proc_claims)
    else:
        late_claims = adv_claims + pol_claims
        job.say("agent_progress", "Citation Verifier", f"Checking {len(late_claims)} more legal claims from the Adversary and the policy check", claims=len(late_claims))
        _claims_queued(job, corpus, late_claims)
        try:
            late = await verifier.verify_all(llm, corpus, route, adv_risks + pol_risks, late_claims, on_result=on_verified)
            ledger = await early + late  # the same order as without the overlap: playbook, Adversary, policy
            proc_ledger = await early_proc
        except BaseException:
            early.cancel(), early_proc.cancel()
            raise
    job.say("agent_done", "Citation Verifier", f"{sum(v.verdict == 'verified' for v in ledger)} verified · {sum(v.verdict == 'partial' for v in ledger)} partial · {sum(v.verdict == 'dropped' for v in ledger)} dropped")

    job.say("agent_start", "Critic", "Re-checking dropped claims and enforcing citation rules")
    healed = await critic.heal(llm, corpus, route, risks, ledger, on_result=on_verified)
    for r, dup in critic.restated_after_verification(risks, ledger):
        r.status = "dropped"
        job.say("hypothesis_dropped", "Critic", f"{r.title.en}: restates {dup} once verified, standing only on law that risk already cites", duplicate_of=dup, title=r.title.en, risk_id=r.id)
    job.say("agent_done", "Critic", f"{len(healed)} claim(s) re-anchored; {sum(r.status == 'dropped' for r in risks)} risk(s) withdrawn")
    held = critic.held_back(risks, ledger)
    if held and all(r.status == "dropped" for r in risks):  # an empty report after an outage would read as "no danger"
        raise LLMError(f"No judge model could be reached, so none of the {len(held)} possible risk(s) could be checked against the law.")
    unfinished = drafter.unfinished(held, review_cut, policy_missed)

    # 6. drafting ----------------------------------------------------------------------
    job.say("agent_start", "Memo Drafter", "Writing the memorandum")
    memo, letter = await drafter.draft(llm, doc.name, facts, route, risks, ledger, wage, job.emit)
    memo.caveats = [*(n.en for n in unfinished), *(["Held back, not refuted: " + "; ".join(r.title.en for r in held) + "."] if held else []), *memo.caveats]
    citizen = drafter.citizen_view(route, risks, ledger, wage, letter, [v for v in proc_ledger if v.verdict != "dropped"], facts.pay_period, complete=not unfinished)
    job.say("agent_done", "Memo Drafter", f"{len(memo.issues)} issues in the memo")
    job.say("step", None, "verify", step="verify")

    privacy.outbound_calls = llm.calls
    privacy.pii_leaks_blocked = llm.blocked
    full_ledger = ledger + proc_ledger
    red_clauses = [c.model_copy(update={"text": red_text(c.text)}) for c in doc.clauses]
    four = None
    if ledger_on:
        four = ledger_mod.build(facts, wage, red_clauses, risks, full_ledger, promises, memo_includes_promises=True)
        job.say("agent_done", "Four Ledgers", f"{len(four.rows)} terms · {sum(len(r.mismatches) for r in four.rows)} mismatches", rows=len(four.rows))
    stats = Stats(
        clauses=len(doc.clauses),
        risks_found=len(risks),
        risks_confirmed=sum(r.status != "dropped" for r in risks),
        claims=len(full_ledger),
        verified=sum(v.verdict == "verified" for v in full_ledger),
        partial=sum(v.verdict == "partial" for v in full_ledger),
        dropped=sum(v.verdict == "dropped" for v in full_ledger),
        llm_calls=len(llm.calls),
        seconds=round(time.time() - t_start, 2),
    )
    result = AnalysisResult(
        job_id=job.id,
        llm_mode=llm.mode,
        # only redacted text is ever stored or served
        document=doc.model_copy(update={"text": red.text, "clauses": red_clauses}),
        policy=policy_doc,
        facts=facts,
        destination=countries.destination(facts.destination_country, facts.is_domestic),
        route=route,
        risks=risks,
        ledger=full_ledger,
        wage=wage,
        memo=memo,
        citizen=citizen,
        privacy=privacy,
        trace=[],
        stats=stats,
        four_ledgers=four,
        unfinished=unfinished,
    )
    if compare:  # the samples: the comparison is part of the result, read from the warmed cache (spec 29 step 5.4)
        job.say("agent_start", "Ablation · plain LLM", "Asking a plain chatbot the same question, for the comparison")
        try:
            result.ablation = await ablation.run(llm, corpus, result)
            job.say("agent_done", "Ablation · plain LLM", f"{result.ablation.supported} of {result.ablation.checkable} checkable citations right")
        except LLMError as e:  # the comparison stays one click away in Checks
            job.say("agent_done", "Ablation · plain LLM", f"Comparison skipped: {str(e)[:160]}")
    job.result = result
    job.status = "done"
    job.say("done", None, f"{stats.risks_confirmed} risks · {stats.verified} verified claims · {stats.dropped} dropped", stats=stats.model_dump())
    result.trace = list(job.events)
    save_result(result)
    return result


# ---------------------------------------------------------------- Four Ledgers


def _add_redactions(privacy: PrivacyReceipt, redactions: list[Redaction]) -> None:
    privacy.redactions += redactions
    for r in redactions:
        privacy.counts[r.kind] = privacy.counts.get(r.kind, 0) + 1


def _promise_rule() -> risk_analyst.Rule:
    return next(r for r in risk_analyst.load_rules() if r.id == ledger_mod.PROMISE_RULE)


def _restat(result: AnalysisResult, calls: int = 0) -> None:
    st = result.stats
    st.risks_found, st.risks_confirmed = len(result.risks), sum(r.status != "dropped" for r in result.risks)
    st.claims = len(result.ledger)
    st.verified, st.partial, st.dropped = (sum(v.verdict == k for v in result.ledger) for k in ("verified", "partial", "dropped"))
    st.llm_calls += calls


def recompute_ledger(result: AnalysisResult, promises: Promises) -> FourLedgers:
    """POST /promises: rebuild the Four Ledgers from the saved result. No LLM object is created, so nothing leaves the
    machine, and so no gate runs here: a promise-gap risk raised on this path is held in `pending_risks`, outside the
    risk list and the citation ledger, and shows as `not_verified_yet` until verify_pending() puts it through the
    verifier. The memo is not redrafted."""
    if promises.note:  # placeholders continue after the result's own; the sentinels never match real text
        seed = {r.placeholder: f"\x00{r.placeholder}" for r in result.privacy.redactions}
        nred = redact(promises.note, seed)
        _add_redactions(result.privacy, nred.redactions)
        promises = promises.model_copy(update={"note": nred.text})
    # the earlier promises' risk no longer describes what the worker says: withdraw it, verified or pending
    old = {r.id for r in result.risks if r.rule_id == ledger_mod.PROMISE_RULE}
    result.risks = [r for r in result.risks if r.id not in old]
    result.ledger = [v for v in result.ledger if v.claim.risk_id not in old]

    pending, pending_claims = [], []
    rule, packs = _promise_rule(), result.route.pack_ids
    finding = risk_analyst.run_fact_check("promise_gap", result.facts, result.wage, packs, promises) if rule.active(packs) else None
    if finding and rule.anchors_for(packs):
        n = 1 + max((int(r.id[1:]) for r in result.risks if r.id[1:].isdigit()), default=0)
        hint = re.compile(risk_analyst.FACT_CLAUSE_HINTS["promise_gap"], re.I)
        ids = [c.id for c in result.document.clauses if hint.search(c.text)][:2]
        risk, pending_claims = risk_analyst._risk_from_rule(rule, n, finding, ids, packs, result.wage)
        pending = [risk]

    _restat(result)
    result.four_ledgers = ledger_mod.build(
        result.facts, result.wage, result.document.clauses, result.risks, result.ledger, promises, memo_includes_promises=False,
        pending_risks=pending, pending_claims=pending_claims,
    )
    save_result(result)
    return result.four_ledgers


NO_JUDGE = "No judge model could be reached, so nothing was checked and nothing changed."


def confirm_term(result: AnalysisResult, months: int) -> FourLedgers:
    """POST /term: the user confirms or corrects the contract term the projection runs over, as with the OCR salary.
    The regex reading can miss or be ambiguous, and the term drives every projected amount. No model call; the
    promises and any pending promise-gap risk stand as they were."""
    result.facts.contract_months = months
    result.facts.contract_months_confirmed = True
    four = result.four_ledgers
    result.four_ledgers = ledger_mod.build(
        result.facts, result.wage, result.document.clauses, result.risks, result.ledger,
        four.promises if four else None, memo_includes_promises=four.memo_includes_promises if four else False,
        pending_risks=four.pending_risks if four else None, pending_claims=four.pending_claims if four else None,
    )
    save_result(result)
    return result.four_ledgers


async def verify_pending(result: AnalysisResult, llm: LLM) -> FourLedgers:
    """POST /promises/verify: the pending promise-gap risk's claims go through the same verifier as in a full run
    (4 gates; the Virtual Bench too if its severity calls for it). Only then does the risk join the risk list."""
    four = result.four_ledgers
    risks, claims = four.pending_risks, four.pending_claims
    rows = await verifier.verify_all(llm, get_corpus(), result.route, risks, claims)
    if critic.held_back(risks, rows):  # it stays pending: an outage withdraws nothing
        raise LLMError(NO_JUDGE)
    for r in risks:  # a risk none of whose claims passed is withdrawn, never shown as advice
        if not any(v.claim.risk_id == r.id and v.verdict != "dropped" for v in rows):
            r.status = "dropped"
    result.risks += risks
    result.ledger += rows
    result.privacy.outbound_calls.extend(llm.calls)
    result.privacy.pii_leaks_blocked += llm.blocked
    _restat(result, len(llm.calls))
    result.four_ledgers = ledger_mod.build(result.facts, result.wage, result.document.clauses, result.risks, result.ledger, four.promises, memo_includes_promises=False)
    save_result(result)
    return result.four_ledgers


async def reverify(result: AnalysisResult, llm: LLM) -> AnalysisResult:
    """POST /reverify (spec 32): the claims citing a section that changed since the check go through the 4 gates
    again, against today's corpus. A risk none of whose claims still pass is withdrawn, never quietly kept. The memo,
    the Citizen view and the Four Ledgers are not redrafted: `reverified_at` marks them as older than the check."""
    found = auth.law_changes(result.job_id)
    changed = {c["citation_id"] for c in found if c["source"] in law_alerts.CHECKABLE}
    rebuilt = {c["citation_id"] for c in found if c["source"] == law_alerts.CORPUS}
    claims = [v.claim for v in result.ledger if v.claim.citation_id in changed]
    if claims:
        ids = {c.id for c in claims}
        by_id = {r.id: r for r in result.risks}
        touched = [by_id[c.risk_id] for c in claims if c.risk_id in by_id]
        # verify_all reads each risk's claim ids: give it only the claims being re-checked
        sub = {r.id: r.model_copy(update={"claim_ids": [i for i in r.claim_ids if i in ids]}) for r in touched}
        rows = await verifier.verify_all(llm, get_corpus(), result.route, list(sub.values()), claims)
        if any(g.unchecked for v in rows for g in v.gates):  # the risks stand as they were, and the notice stays
            raise LLMError(NO_JUDGE)
        for rid, s in sub.items():  # a bench that sat again sets the risk's severity, as in a full run
            by_id[rid].bench, by_id[rid].severity = s.bench, s.severity
        new = {v.claim.id: v for v in rows}
        before = {v.claim.id: v.verdict for v in result.ledger if v.claim.id in ids}
        result.ledger = [new.get(v.claim.id, v) for v in result.ledger]
        for r in touched:
            if r.status != "dropped" and not any(v.claim.risk_id == r.id and v.verdict != "dropped" for v in result.ledger):
                r.status = "dropped"
        result.reverified_claims = sorted(i for i in ids if new[i].verdict != before.get(i))
        result.privacy.outbound_calls.extend(llm.calls)
        result.privacy.pii_leaks_blocked += llm.blocked
        _restat(result, len(llm.calls))
    result.reverified_at = time.time()
    result.trace.append(TraceEvent(t=result.trace[-1].t if result.trace else 0.0, type="reverified", agent="verifier",
                                   message=f"re-verified {len(claims)} claims after a law change",
                                   data={"citations": sorted(changed), "changed": result.reverified_claims}))
    save_result(result)  # re-indexes: the hashes now describe today's text
    auth.clear_law_changes(result.job_id, law_alerts.CHECKABLE, sorted(changed))
    # our copy caught up with these, so "not updated yet" is over too; the freshness watch flags them again if it is not
    auth.clear_law_changes(result.job_id, (law_alerts.UPSTREAM,), sorted(rebuilt))
    return result


def _run_path(job_id: str):
    return config.RUNS_DIR / f"{job_id}.json.enc"


# Every request on one analysis works on one object, for as long as any of them holds it: a council answer that takes
# half a minute must not save over the contract term the user confirmed meanwhile.
_open: weakref.WeakValueDictionary[str, AnalysisResult] = weakref.WeakValueDictionary()
_deleted: set[str] = set()  # an answer still on its way must not write a deleted analysis back
_disk = threading.Lock()  # one save or delete at a time: requests come from the event loop and from worker threads


def save_result(result: AnalysisResult) -> None:
    """The only way results reach disk: encrypted (see ain/vault.py)."""
    with _disk:
        if result.job_id in _deleted:
            return
        config.RUNS_DIR.mkdir(parents=True, exist_ok=True)
        path = _run_path(result.job_id)
        part = path.with_suffix(".part")  # then renamed: a server stopped half way through never leaves half a result
        part.write_bytes(vault.encrypt(result.model_dump_json().encode("utf-8")))
        part.replace(path)
        _open[result.job_id] = result
    law_alerts.index(result)  # which sections this result cites, hashed as checked (spec 32)


def load_result(job_id: str) -> AnalysisResult | None:
    job = JOBS.get(job_id)
    if job and job.result:
        return job.result
    if (result := _open.get(job_id)) is not None:
        return result
    path = _run_path(job_id)
    if path.exists():
        return _open.setdefault(job_id, AnalysisResult.model_validate_json(vault.decrypt(path.read_bytes())))
    return None


def has_analysis(job_id: str) -> bool:
    """Whether the job can be opened: at work, or with a saved result. A failed run leaves only its row in the database."""
    job = JOBS.get(job_id)
    return (job is not None and job.status != "error") or _run_path(job_id).exists()


def delete_result(job_id: str) -> None:
    job = JOBS.pop(job_id, None)
    if job and job.task and not job.task.done():  # nobody is left to read what it finds
        job.task.get_loop().call_soon_threadsafe(job.task.cancel)
    with _disk:
        _deleted.add(job_id)
        _open.pop(job_id, None)
        _run_path(job_id).unlink(missing_ok=True)
