"""HTTP API for the Jukti (যুক্তি) UI.

    uvicorn ain.api:app --port 8000        (from backend/)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError
from sse_starlette.sse import EventSourceResponse

from ain import auth, automation, config, countries, coverage, law_alerts, mcp_server, naming, seat_health
from ain.agents import ablation, council, ingestion
from ain.auth import Principal, owned_job, require_account, require_principal
from ain.export import memo_docx
from ain.llm import LLM, LLMError, PIILeakError
from ain.llm import cooling as llm_cooling  # /api/health (spec 34.2d)
from ain.llm import _get_cache as _llm_cache  # entry count for /api/metrics
from ain.models import (
    AblationResult,
    AnalysisResult,
    CouncilChatRequest,
    CouncilChatResponse,
    CouncilDeliberateRequest,
    CouncilDeliberateResponse,
    CouncilMember,
    Credentials,
    Destination,
    FourLedgers,
    JobSummary,
    Me,
    Promises,
    Risk,
    Section,
)
from ain.orchestrator import (
    JOBS, confirm_term, delete_result, has_analysis, load_result, new_job, recompute_ledger, reverify, run_pipeline, running_jobs, save_result, verify_pending,
)
from ain.retrieval import get_corpus, read_bm25_pin

MAX_BYTES = 15 * 1024 * 1024
MAX_RUNNING = 10  # runs at once, all visitors together: the hosted server has 0.5 GB of memory
MAX_SALARY = 10_000_000  # a month, in any currency: more is a slip of the finger
ALLOWED = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

# The sample gallery (spec 33 step 0.3). Entries that share a `scenario` are variants of one row; `primary` is the one
# a tap on the row runs. Titles follow one grammar, "<country or place> · <who or what>", and reach no prompt; `shows`
# is written from the sample's gold expectations, never as a count that a warm could change. Ids and files are fixed:
# the replay cache, comparisons.json, the Counsel tour and README links key on them.
SAMPLE_GROUPS = ("abroad", "notice", "factory", "control")
_MY = {
    "group": "abroad", "scenario": "migrant_my", "country": "MY",
    "title": {"bn": "মালয়েশিয়া · মেশিন অপারেটর", "en": "Malaysia · machine operator"},
    "who": {"bn": "মেশিন অপারেটর", "en": "machine operator"},
    "shows": {"bn": "পাসপোর্ট আটকে, ফি কাটা, কম বেতন", "en": "Passport held, fee deducted, low pay"},
}
_SA = {
    "group": "abroad", "scenario": "migrant_sa", "country": "SA",
    "title": {"bn": "সৌদি আরব · নির্মাণ শ্রমিক", "en": "Saudi Arabia · construction labourer"},
    "who": {"bn": "নির্মাণ শ্রমিক", "en": "construction labourer"},
}
_BOTH = ["citizen", "counsel"]
SAMPLES = [
    {
        "id": "migrant_photo",
        "file": "migrant_my_contract_photo.jpg",
        "kind": "image",
        **_MY,
        "variant": {"bn": "ছবি", "en": "Photo"},
        "primary": True,
        "proves": {"en": "A phone photo becomes a verified memo: OCR, a salary check, then Malaysian and Bangladeshi law"},
        "featured": True,
        "new": False,
        "surfaces": _BOTH,
    },
    {
        "id": "migrant_text",
        "file": "migrant_my_contract.txt",
        "promises_file": "migrant_text.json",  # fictional; loaded only when ledger.enabled is on
        "kind": "text",
        **_MY,
        "variant": {"bn": "লেখা", "en": "Text"},
        "primary": False,
        "proves": {"en": "The same contract as text: the sample the guided tour runs"},
        "featured": False,
        "new": False,
        "surfaces": _BOTH,
    },
    {
        "id": "migrant_sa",
        "file": "migrant_sa_contract.txt",
        "kind": "text",
        **_SA,
        "variant": {"bn": "চুক্তি", "en": "Contract"},
        "primary": True,
        "shows": {"bn": "পাসপোর্ট আটকে, ফেরার টিকিট নেই", "en": "Passport held, no ticket home"},
        "proves": {"en": "Country routing: Saudi law is cited, Malaysian law never"},
        "featured": False,
        "new": False,
        "surfaces": _BOTH,
    },
    {
        "id": "migrant_sa_policy",
        "file": "migrant_sa_contract.txt",
        "policy_file": "employer_policy_sample.txt",
        "kind": "text",
        **_SA,
        "variant": {"bn": "+ কোম্পানির নীতি", "en": "+ employer's policy"},
        "primary": False,
        "shows": {"bn": "কোম্পানি কি নিজের কথা ভাঙছে?", "en": "Does it break the company's own promises?"},
        "proves": {"en": "The contract checked against the employer's own published promises"},
        "featured": False,
        "new": False,
        "surfaces": _BOTH,
    },
    {
        "id": "migrant_sa_domestic",
        "file": "migrant_sa_domestic.txt",
        "kind": "text",
        "group": "abroad",
        "scenario": "migrant_sa_domestic",
        "country": "SA",
        "title": {"bn": "সৌদি আরব · গৃহকর্মী", "en": "Saudi Arabia · housemaid"},
        "who": {"bn": "গৃহকর্মী", "en": "housemaid"},
        "act": "SA-DOMESTIC-2024",  # the regime the sample proves (spec 33 step 1.2)
        "variant": None,
        "primary": True,
        "shows": {"bn": "শ্রম আইন নয়, গৃহকর্মী প্রবিধান", "en": "The Domestic Workers Regulation, not the Labor Law"},
        "proves": {"en": "Regime switch: Labor Law Art. 7 → the Domestic Workers Regulation"},
        "featured": False,
        "new": True,
        "surfaces": _BOTH,
    },
    {
        "id": "migrant_mv",
        "file": "migrant_mv_contract.txt",
        "kind": "text",
        "group": "abroad",
        "scenario": "migrant_mv",
        "country": "MV",
        "title": {"bn": "মালদ্বীপ · রাজমিস্ত্রি", "en": "Maldives · mason"},
        "who": {"bn": "রাজমিস্ত্রি", "en": "mason"},
        "variant": None,
        "primary": True,
        "shows": {"bn": "দ্বীপ ছাড়া নিষেধ, ফি কাটা", "en": "May not leave the island, fee deducted"},
        "proves": {"en": "A ninth destination: Maldivian law is cited, with its later amendments flagged"},
        "featured": False,
        "new": False,
        "surfaces": [],  # hidden until its warm: a run would spend the free quota live (scripts/replay_check.py)
    },
    {
        "id": "rmg_epz",
        "file": "rmg_dhaka_epz.txt",
        "kind": "text",
        "group": "factory",
        "scenario": "rmg_epz",
        "country": "BD",
        "title": {"bn": "ঢাকা ইপিজেড · কারখানা ও ক্রেতা", "en": "Dhaka EPZ · factory and EU buyer"},
        "who": {"bn": "কারখানা ও ক্রেতা", "en": "factory and EU buyer"},
        # the regime the sample proves: Counsel's Law column shows this act's existing short label (naming.SHORT_ACT)
        "act": "BD-EPZLABOUR-2019",
        "variant": None,
        "primary": True,
        "shows": {"bn": "এখানে শ্রম আইন নয়, ইপিজেড আইন", "en": "The EPZ Act, not the Labour Act"},
        "proves": {"en": "Regime switch: the EPZ Act replaces the Labour Act"},
        "featured": False,
        "new": False,
        "surfaces": _BOTH,
    },
    {
        "id": "control",
        "file": "control_clean.txt",
        "kind": "text",
        "group": "control",
        "scenario": "control",
        "country": "BD",
        "title": {"bn": "গাজীপুর · আইনসম্মত চুক্তি", "en": "Gazipur · compliant agreement"},
        "who": {"bn": "আইনসম্মত চুক্তি", "en": "compliant agreement"},
        "variant": None,
        "primary": True,
        "shows": {"bn": "আইনসম্মত, ঝুঁকি থাকার কথা নয়", "en": "Compliant terms: should raise no risk"},
        "proves": {"en": "Precision: compliant terms should raise no risk"},
        "featured": False,
        "new": False,
        "surfaces": ["counsel"],
    },
]

PURGE_EVERY_S = 3600
log = logging.getLogger("ain.api")

app = FastAPI(title="Jukti API", version="1.0")
# added first so CORS stays outermost: preflights are answered and a 403 still carries CORS headers
app.add_middleware(auth.SecurityMiddleware, origins=config.cors_origins(), max_body={"/api/analyze": 2 * MAX_BYTES + 1024 * 1024})  # a contract and a policy
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Last-Event-ID"],
)
_tasks: set[asyncio.Task] = set()


def _background(coro) -> None:
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


def _delete_job_files(job_ids: list[str]) -> None:
    for job_id in job_ids:
        delete_result(job_id)


@app.on_event("startup")
async def warm() -> None:
    config.llm_mode()  # a bad AIN_LLM_MODE or AIN_LEDGER stops the start here, not at the first request
    config.ledger_enabled()
    config.alerts_enabled()  # and a bad AIN_ALERTS
    read_bm25_pin()  # so does a missing bm25_pinned.json: searching without it would miss the warmed cache
    async def _warm():
        corpus = await asyncio.to_thread(get_corpus)
        if corpus.dense_ready:
            await asyncio.to_thread(corpus.search, "warm up", None, 1)

    async def _purge():
        while True:
            try:
                _delete_job_files(await asyncio.to_thread(auth.purge_expired))
            except Exception as e:  # noqa: BLE001 - one locked database must not end the purge until the next restart
                log.warning("purge of expired guests failed, trying again later: %s", e)
            await asyncio.sleep(PURGE_EVERY_S)

    async def _law_scan():  # spec 32: index older jobs once, then compare every cited section with today's corpus
        def scan():
            if not auth.citations_count():
                law_alerts.backfill()
            return law_alerts.scan()
        try:
            n = await asyncio.to_thread(scan)
            if n:
                log.info("law-change alerts: %d new", n)
        except Exception as e:  # noqa: BLE001 - alerts never stop the app from starting
            log.warning("law-change scan failed: %s", e)

    _background(_warm())
    _background(_law_scan())
    _background(_purge())
    _background(seat_health.check_seats())  # live only; one ping per judge model, kept for six hours
    if mcp_server.http_token():
        _mcp_stop.clear()
        _background(mcp_server.serve_http_sessions(_mcp_stop))


@app.on_event("shutdown")
async def _stop_mcp() -> None:
    _mcp_stop.set()


# MCP over streamable HTTP (POST /api/mcp), only when AIN_MCP_TOKEN is set; stdio needs no server: python -m ain.mcp_server
_mcp_stop = asyncio.Event()
if mcp_server.http_token():
    app.router.routes.extend(mcp_server.http_routes())


# ---------------------------------------------------------------- accounts


def _start_session(response: Response, p: Principal, token: str) -> Me:
    auth.set_cookie(response, token, p.expires_at)
    return Me(kind="account", email=p.email)


@app.post("/api/auth/signup", response_model=Me)
def signup(body: Credentials, request: Request, response: Response) -> Me:
    if auth.LIMITER.blocked("signup", auth.SIGNUP_LIMIT, auth.SIGNUP_WINDOW):  # one shared limit: no visitor IP behind Vercel
        raise HTTPException(429, "Too many sign-ups right now. Try again later.")
    auth.LIMITER.hit("signup")
    p, token = auth.signup(body.email, body.password, auth.principal(request))
    return _start_session(response, p, token)


@app.post("/api/auth/login", response_model=Me)
def login(body: Credentials, request: Request, response: Response) -> Me:
    key = f"login-email:{body.email.strip().lower()}"  # per email: behind Vercel every visitor shares a few proxy IPs
    if auth.LIMITER.blocked(key, auth.LOGIN_LIMIT, auth.LOGIN_WINDOW):
        raise HTTPException(429, "Too many failed sign-in attempts. Try again in 15 minutes.")
    try:
        p, token = auth.login(body.email, body.password, auth.principal(request))
    except HTTPException:
        auth.LIMITER.hit(key)
        raise
    return _start_session(response, p, token)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict:
    p = auth.principal(request)
    if p is not None:
        auth.logout(p)
    auth.clear_cookie(response)
    return {"ok": True}


@app.get("/api/auth/me", response_model=Me)
def me(request: Request, response: Response) -> Me:
    p = auth.principal(request)
    if p is None:
        return Me(kind=None)
    if not p.is_guest:
        auth.set_cookie(response, request.cookies[auth.COOKIE], p.expires_at)  # keep the browser cookie in step with the sliding expiry
    return Me(kind=p.kind, email=p.email)


@app.delete("/api/auth/me")
def delete_account(response: Response, p: Principal = Depends(require_account)) -> dict:
    """Right to erasure: the account, its sessions, and every analysis it owns."""
    _delete_job_files(auth.delete_user(p.user_id))
    auth.clear_cookie(response)
    return {"ok": True}


@app.get("/api/jobs", response_model=list[JobSummary])
def my_jobs(request: Request) -> list[JobSummary]:
    p = auth.principal(request)
    if not p:
        return []
    counts = auth.law_change_counts(p.user_id) if config.alerts_enabled() else {}
    return [JobSummary(**j, law_changed=counts.get(j["job_id"], 0)) for j in auth.list_jobs(p.user_id) if has_analysis(j["job_id"])]


@app.delete("/api/jobs/{job_id}", dependencies=[Depends(owned_job)])
def delete_job(job_id: str) -> dict:
    job = JOBS.get(job_id)
    if job and job.status in ("running", "waiting"):
        raise HTTPException(409, "The analysis is still running.")
    auth.forget_job(job_id)
    delete_result(job_id)
    return {"ok": True}


# ---------------------------------------------------------------- analysis


@app.get("/api/health")
def health() -> dict:
    corpus = get_corpus()
    return {
        "ok": True,
        "llm_mode": config.llm_mode(),
        "providers": {p: bool(config.provider(p).api_key) for p in ("groq", "openrouter")},
        "corpus_sections": len(corpus.sections),
        "acts": len({s.act_key for s in corpus.sections}),
        "dense_retrieval": corpus.dense_ready,
        "bm25_pinned": corpus.bm25_pinned_sections is not None,
        "bm25_pinned_sections": corpus.bm25_pinned_sections,  # the corpus size the search statistics were pinned at
        "ocr": ingestion.ocr_available(),  # false: the citizen app reads a new photo on the device instead (spec 28)
        "four_ledgers": config.ledger_enabled(),
        "seats": [h.model_dump() for h in seat_health.last()],  # empty until the live startup check has run
        "cooling": llm_cooling(),  # free models sitting out a cool-down after a 429 (spec 34.2d), with seconds left
    }


EVAL_FILES = (config.BACKEND / "eval" / "last_eval.json", config.BACKEND / "eval" / "results_snapshot.json")
EVAL_FIELDS = ("document", "risks_confirmed", "adversary_risks", "recall", "precision", "citation_validity", "claims", "dropped", "ablation_plain_supported", "mode")


@app.get("/api/metrics")
async def metrics() -> dict:
    """What the /docs page shows live: corpus make-up, model routing, LLM cache size, MCP surface, last eval run."""
    corpus = get_corpus()
    packs: dict[str, int] = {}
    kinds: dict[str, int] = {}
    for s in corpus.sections:
        kinds[s.kind] = kinds.get(s.kind, 0) + 1
        for p in s.packs:
            packs[p] = packs.get(p, 0) + 1

    def _route(r: config.RoleConfig | None) -> dict | None:
        return {"provider": r.provider, "model": r.model, "fallbacks": list(r.fallbacks)} if r else None

    roles = [{"role": n, **_route(r), "backup": _route(r.backup)} for n in config.role_names() if (r := config.role(n))]
    eval_file = next((f for f in EVAL_FILES if f.exists()), None)
    rows = json.loads(eval_file.read_text(encoding="utf-8"))["results"] if eval_file else []
    try:
        cache_entries = await asyncio.to_thread(lambda: len(_llm_cache()))
    except Exception:  # an unreadable cache never breaks the docs page
        cache_entries = None
    return {
        "corpus": {
            "sections": len(corpus.sections),
            "acts": len({s.act_key for s in corpus.sections}),
            "by_pack": sorted(({"pack": p, "sections": n} for p, n in packs.items()), key=lambda x: -x["sections"]),
            "by_kind": kinds,
            "countries": len(countries.load_countries()),
        },
        "llm": {"mode": config.llm_mode(), "cache_entries": cache_entries, "roles": roles},
        "mcp": {"tools": [t.name for t in await mcp_server.server.list_tools()], "http_enabled": bool(mcp_server.http_token())},
        "eval": {"source": eval_file.name if eval_file else None, "results": [{k: r.get(k) for k in EVAL_FIELDS} for r in rows]},
    }



@app.get("/api/corpus/freshness")
async def corpus_freshness(request: Request, force: bool = False) -> dict:
    """For the n8n law-freshness workflow: which corpus sections changed on bdlaws since we built the corpus.
    Off (404) unless AIN_AUTOMATION_TOKEN is set; needs `Authorization: Bearer <token>`."""
    if not automation.token():
        raise HTTPException(404, "Not Found")
    if not automation.authorized(request.headers.get("authorization")):
        raise HTTPException(401, "Missing or wrong bearer token", headers={"WWW-Authenticate": "Bearer"})
    return await automation.law_freshness(force=force)

COMPARISONS_FILE = config.DEMO_DIR / "comparisons.json"


def sample_comparisons() -> dict[str, dict]:
    """Each sample's plain-chatbot comparison from its last clean warm (scripts.warm_clean writes it; spec 29 step 5.4)."""
    try:
        return json.loads(COMPARISONS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def sample_law(s: dict) -> dict | None:
    """The act a sample's row names in Counsel (spec 33 step 0.3), from the short labels the citations use; never typed."""
    if "act" not in s:
        return None
    en, bn = naming.SHORT_ACT[s["act"]]
    return {"en": en, "bn": bn}


@app.get("/api/samples")
def samples() -> list[dict]:
    comparisons = sample_comparisons()
    return [
        {**{k: v for k, v in s.items() if k not in ("file", "policy_file", "promises_file", "act")}, "with_policy": "policy_file" in s,
         "comparison": comparisons.get(s["id"]), "law": sample_law(s)}
        for s in SAMPLES
        if (config.DEMO_DIR / "docs" / s["file"]).exists()
    ]


@app.get("/api/countries")
def destination_countries() -> list[Destination]:
    """Destination countries whose labour law is in the corpus (for the country picker)."""
    return [countries.as_destination(c) for c in countries.load_countries()]


@app.get("/api/coverage")
def coverage_report() -> dict:
    """What law, rule cells and samples each destination has (spec 33). Public: counts only, no job data."""
    return coverage.report()


async def _read_upload(file: UploadFile) -> tuple[str, bytes]:
    name = os.path.basename(file.filename or "upload")
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED:
        raise HTTPException(415, f"Unsupported file type {ext or '(none)'}. Use PDF, DOCX, TXT or an image.")
    if (file.size or 0) > MAX_BYTES:  # before it is read into memory
        raise HTTPException(413, auth.TOO_LARGE)
    return name, await file.read()


@app.post("/api/analyze")
async def analyze(
    file: UploadFile | None = File(None),
    sample_id: str | None = Form(None),
    llm_mode: str | None = Form(None),
    destination_country: str | None = Form(None),
    policy: UploadFile | None = File(None),  # the employer's own policy or handbook, checked against the contract
    promises: str | None = Form(None),  # Four Ledgers: what the worker was told, as JSON (see models.Promises)
    ocr_lines: str | None = Form(None),  # a photo read on the device, as JSON [{text, conf}] (spec 28); no file then
    ocr_name: str | None = Form(None),  # that photo's file name
    owner: Principal = Depends(require_principal),
) -> dict:
    policy_doc = None
    told = _parse_promises(promises) if promises else None
    lines = None
    if ocr_lines is not None:
        if file is not None or sample_id:
            raise HTTPException(400, "Send ocr_lines instead of a file or sample_id, not with one.")
        try:
            lines = ingestion.parse_ocr_lines(ocr_lines)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        name, data, kind = os.path.basename(ocr_name or "photo.jpg")[:120] or "photo.jpg", b"", None
    elif file is not None:
        name, data = await _read_upload(file)
        kind = None
    elif sample_id:
        sample = next((s for s in SAMPLES if s["id"] == sample_id), None)
        if not sample:
            raise HTTPException(404, "Unknown sample")
        name = sample["file"]
        data = (config.DEMO_DIR / "docs" / name).read_bytes()
        kind = "sample" if sample["kind"] == "text" else None
        if "policy_file" in sample:
            policy_doc = ((config.DEMO_DIR / "docs" / sample["policy_file"]).read_bytes(), sample["policy_file"])
        if told is None and "promises_file" in sample and config.ledger_enabled():
            told = Promises.model_validate_json((config.DEMO_DIR / "promises" / sample["promises_file"]).read_text(encoding="utf-8"))
    else:
        raise HTTPException(400, "Send a file or a sample_id.")
    if llm_mode and llm_mode not in ("live", "replay", "fake"):
        raise HTTPException(400, "llm_mode must be live, replay or fake")
    if llm_mode and config.allowed_mode(llm_mode) != llm_mode:
        raise HTTPException(403, f"This server runs in {config.llm_mode()} mode; a request cannot raise it.")
    if destination_country and not countries.by_name(destination_country):
        raise HTTPException(400, "Unknown destination_country. See /api/countries.")
    if policy is not None:
        policy_name, policy_data = await _read_upload(policy)
        policy_doc = (policy_data, policy_name)

    if running_jobs() >= MAX_RUNNING:
        raise HTTPException(503, "Too many analyses are running right now. Please try again in a minute.")

    job = new_job(name)
    auth.record_job(owner.user_id, job.id, name)
    async def run_and_notify():
        await automation.notify_job(await run_pipeline(job, data, name, kind, config.allowed_mode(llm_mode), destination=destination_country,
                                                       policy=policy_doc, promises=told, ocr_lines=lines, compare=bool(sample_id)))

    task = job.task = asyncio.create_task(run_and_notify())
    _tasks.add(task)
    task.add_done_callback(lambda t: (_tasks.discard(t), t.exception() if not t.cancelled() else None))
    return {"job_id": job.id, "name": name}


def _parse_promises(raw: str) -> Promises:
    if not config.ledger_enabled():
        raise HTTPException(400, "Promises need the Four Ledgers feature, which is off (ledger.enabled in config.yaml, or AIN_LEDGER).")
    try:
        return Promises.model_validate_json(raw)
    except ValidationError as e:
        raise HTTPException(422, f"Invalid promises: {e.errors(include_url=False)}") from None


@app.get("/api/jobs/{job_id}", dependencies=[Depends(owned_job)])
def job_status(job_id: str) -> dict:
    job = JOBS.get(job_id)
    if not job:
        if r := load_result(job_id):
            return {"job_id": job_id, "status": "done", "events": 0, "error": None, "error_code": None, "law_changed": _law_changed(r)}
        raise HTTPException(404, "Unknown job")
    r = job.result if job.status == "done" else None
    return {"job_id": job.id, "status": job.status, "events": len(job.events), "error": job.error, "error_code": job.error_code,
            "law_changed": _law_changed(r)}


def _law_changed(r: AnalysisResult | None) -> list[dict]:
    if r is None or not config.alerts_enabled():
        return []
    return [c.model_dump() for c in law_alerts.changes_for(r.job_id, r)]


@app.get("/api/jobs/{job_id}/events", dependencies=[Depends(owned_job)])
async def job_events(job_id: str, last_event_id: int | None = None):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")

    async def gen():
        start = (last_event_id + 1) if last_event_id is not None else 0
        async for i, ev in job.stream(start):
            if ev is None:
                yield {"event": "ping", "data": "{}"}
                continue
            yield {"id": str(i), "event": "trace", "data": ev.model_dump_json()}
        yield {"event": "end", "data": json.dumps({"status": job.status, "error": job.error, "code": job.error_code})}

    return EventSourceResponse(gen())


class ConfirmBody(BaseModel):
    field: str = "salary"
    value: str


@app.post("/api/jobs/{job_id}/confirm", dependencies=[Depends(owned_job)])
async def confirm(job_id: str, body: ConfirmBody) -> dict:  # async: it wakes the run, which lives on the event loop
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    if job.status != "waiting":
        raise HTTPException(409, "Too late: the check went on with the salary read from the photo. If that is wrong, send the contract again.")
    digits = re.sub(r"[^\d.]", "", body.value.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")))
    try:
        value = float(digits)
    except ValueError:
        raise HTTPException(422, "Not a number") from None
    if not 0 < value <= MAX_SALARY:
        raise HTTPException(422, "Enter the monthly salary as a positive number, 10,000,000 at most.")
    job.confirm(value)
    return {"ok": True, "value": value}


def _result_or_409(job_id: str) -> AnalysisResult:
    r = load_result(job_id)
    if r is None:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown job")
        raise HTTPException(409, f"Job is {job.status}" + (f": {job.error}" if job.error else ""))
    return r


@app.get("/api/jobs/{job_id}/result", response_model=AnalysisResult, dependencies=[Depends(owned_job)])
def result(job_id: str) -> AnalysisResult:
    return naming.for_reading(_result_or_409(job_id))


@app.post("/api/jobs/{job_id}/promises", response_model=FourLedgers, dependencies=[Depends(owned_job)])
def update_promises(job_id: str, body: Promises) -> FourLedgers:
    """Add or change what the worker was told and recompute the Four Ledgers from the saved result: no model call."""
    if not config.ledger_enabled():
        raise HTTPException(404, "Not Found")
    return recompute_ledger(_result_or_409(job_id), body)


@app.post("/api/jobs/{job_id}/promises/verify", response_model=FourLedgers, dependencies=[Depends(owned_job)])
async def verify_promises(job_id: str) -> FourLedgers:
    """Put a promise-gap risk raised by /promises through the 4 gates (model calls). Until then it is `not_verified_yet`.
    The claims sent are playbook text and statute text only; the LLM layer's PII guard still checks every payload."""
    if not config.ledger_enabled():
        raise HTTPException(404, "Not Found")
    r = _result_or_409(job_id)
    if r.four_ledgers is None or not r.four_ledgers.pending_risks:
        raise HTTPException(409, "Nothing is waiting for verification.")
    try:
        return await verify_pending(r, LLM(mode=config.allowed_mode(r.llm_mode)))
    except PIILeakError:
        raise HTTPException(422, PII_MESSAGE) from None
    except LLMError as e:
        raise HTTPException(502, "The verifier could not reach a judge model just now. Please try again.") from e


@app.get("/api/jobs/{job_id}/law-diff/{citation_id}", dependencies=[Depends(owned_job)])
def law_diff(job_id: str, citation_id: str) -> dict:
    """The cited section as the gates saw it (the snapshot in the saved ledger) against today's corpus record.
    Both are verbatim; the UI draws the word diff (spec 32)."""
    if not config.alerts_enabled():
        raise HTTPException(404, "Not Found")
    r = _result_or_409(job_id)
    changes = [c for c in law_alerts.changes_for(job_id, r) if c.citation_id == citation_id]
    old = next((v.section for v in r.ledger if v.claim.citation_id == citation_id and v.section is not None), None)
    if not changes or old is None:
        raise HTTPException(404, "No law change for this citation")
    return {"old": old, "new": get_corpus().get(citation_id), "sources": [c.source for c in changes]}


@app.post("/api/jobs/{job_id}/reverify", response_model=AnalysisResult)
async def reverify_job(job_id: str, p: Principal = Depends(owned_job)) -> AnalysisResult:
    """Re-run only the claims whose cited section changed through the 4 gates (model calls) and save. Upstream-only
    changes wait for the corpus rebuild: re-checking against our old copy would prove nothing."""
    if not config.alerts_enabled():
        raise HTTPException(404, "Not Found")
    r = _result_or_409(job_id)
    if not any(c.source in law_alerts.CHECKABLE for c in law_alerts.changes_for(job_id, r)):
        raise HTTPException(409, "No changed law can be re-checked yet.")
    auth.spend_guest_call(p, "reverify")
    try:
        return naming.for_reading(await reverify(r, LLM(mode=config.allowed_mode(r.llm_mode))))
    except PIILeakError:
        raise HTTPException(422, PII_MESSAGE) from None
    except LLMError as e:
        raise HTTPException(502, "The verifier could not reach a judge model just now. Please try again.") from e


class TermBody(BaseModel):
    months: int = Field(gt=0, le=240)


@app.post("/api/jobs/{job_id}/term", response_model=FourLedgers, dependencies=[Depends(owned_job)])
def confirm_contract_term(job_id: str, body: TermBody) -> FourLedgers:
    """Confirm or correct the contract term the projection runs over (like the OCR salary check). No model call."""
    if not config.ledger_enabled():
        raise HTTPException(404, "Not Found")
    return confirm_term(_result_or_409(job_id), body.months)


@app.get("/api/jobs/{job_id}/memo.docx", dependencies=[Depends(owned_job)])
def memo(job_id: str) -> Response:
    r = _result_or_409(job_id)
    return Response(
        memo_docx(r),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="jukti-memo-{job_id}.docx"'},
    )


@app.post("/api/jobs/{job_id}/ablation", response_model=AblationResult)
async def run_ablation(job_id: str, p: Principal = Depends(owned_job)) -> AblationResult:
    r = _result_or_409(job_id)
    if r.ablation is None:  # a stored comparison is free to show again
        auth.spend_guest_call(p, "ablation")
        try:
            r.ablation = await ablation.run(LLM(mode=config.allowed_mode(r.llm_mode)), get_corpus(), r)
        except LLMError as e:
            raise HTTPException(502, "The comparison could not run just now. Please try again.") from e
        save_result(r)
    return r.ablation


@app.get("/api/council", response_model=list[CouncilMember])
def council_members() -> list[CouncilMember]:
    return council.members(LLM(mode=council.chat_mode(config.llm_mode())))


PII_MESSAGE = "Your message contains personal identifiers (a phone number, NID, passport, account or name). Please remove them and ask again."


def _council_risk(r: AnalysisResult, risk_id: str | None) -> Risk | None:
    if not risk_id:
        return None
    risk = next((k for k in r.risks if k.id == risk_id), None)
    if risk is None:
        raise HTTPException(404, "Unknown risk")
    return risk


def _save_council_calls(r: AnalysisResult, llm: LLM) -> None:
    """The privacy receipt lists every call that left the machine, also when the council then failed to answer."""
    if llm.calls:
        r.privacy.outbound_calls.extend(llm.calls)
        save_result(r)


@app.post("/api/jobs/{job_id}/council/chat", response_model=CouncilChatResponse)
async def council_chat(job_id: str, body: CouncilChatRequest, p: Principal = Depends(owned_job)) -> CouncilChatResponse:
    r = _result_or_409(job_id)
    unknown = [m for m in body.members if m not in council.BY_ID]
    if unknown:
        raise HTTPException(422, f"Unknown council member: {', '.join(unknown)}")
    risk = _council_risk(r, body.risk_id)
    auth.spend_guest_call(p, "council")
    llm = LLM(mode=council.chat_mode(r.llm_mode))
    try:
        replies = await council.chat(llm, r, body.message.strip(), body.members, risk, body.history, body.language)
    except PIILeakError:
        raise HTTPException(422, PII_MESSAGE) from None
    except LLMError as e:
        raise HTTPException(502, "The council could not answer just now. Please try again.") from e
    finally:
        _save_council_calls(r, llm)
    return CouncilChatResponse(replies=replies)


@app.post("/api/jobs/{job_id}/council/deliberate", response_model=CouncilDeliberateResponse)
async def council_deliberate(job_id: str, body: CouncilDeliberateRequest, p: Principal = Depends(owned_job)) -> CouncilDeliberateResponse:
    """Round 2: the members respond to each other's first answers, then the Chief Justice rules."""
    r = _result_or_409(job_id)
    if len({x.member for x in body.replies if x.member in council.BY_ID}) < 2:
        raise HTTPException(422, "Deliberation needs first answers from at least two council members.")
    risk = _council_risk(r, body.risk_id)
    auth.spend_guest_call(p, "council")
    llm = LLM(mode=council.chat_mode(r.llm_mode))
    try:
        rebuttals, ruling = await council.deliberate(llm, r, body.message.strip(), body.replies, risk, body.history, body.language)
    except PIILeakError:
        raise HTTPException(422, PII_MESSAGE) from None
    except LLMError as e:
        raise HTTPException(502, "The council could not answer just now. Please try again.") from e
    finally:
        _save_council_calls(r, llm)
    return CouncilDeliberateResponse(rebuttals=rebuttals, ruling=ruling)


@app.get("/api/corpus/{citation_id}", response_model=Section)
def corpus_section(citation_id: str) -> Section:
    sec = get_corpus().get(citation_id)
    if not sec:
        raise HTTPException(404, "No such section")
    return sec
