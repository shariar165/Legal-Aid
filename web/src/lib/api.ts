/** Typed client for the Jukti backend (FastAPI, see backend/ain/api.py). */

import type { L10n } from "./citizen/i18n";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Severity = "critical" | "high" | "medium" | "low";
export type Verdict = "verified" | "partial" | "dropped";
export type GateStatus = "pass" | "warn" | "fail" | "skip";

/** the sample gallery's groups (spec 33 step 0.3); `control` is Counsel's precision check */
export type SampleGroup = "abroad" | "notice" | "factory" | "control";

export interface Sample {
  id: string;
  kind: "text" | "image";
  /** "<country or place> · <who or what>"; the analyzing screen names the sample with it (spec 29 step 4.4) */
  title: L10n;
  group: SampleGroup;
  /** entries that share a scenario are variants of one row */
  scenario: string;
  /** the variant's pill label (ছবি / লেখা / + কোম্পানির নীতি); null for a scenario with one entry */
  variant: L10n | null;
  /** the variant a tap on the row itself runs */
  primary: boolean;
  /** registry code of the destination, or BD */
  country: string;
  who: L10n;
  /** one line on what the sample shows */
  shows: L10n;
  /** Counsel's "what it proves" line */
  proves: { en: string };
  /** Citizen home's one-tap sample (exactly one) */
  featured: boolean;
  /** the "নতুন" badge */
  new: boolean;
  surfaces: ("citizen" | "counsel")[];
  /** the act the sample is about, from the citations' own short labels (e.g. the EPZ Act); null when the country says it */
  law?: L10n | null;
  /** the sample also sends the employer's own policy */
  with_policy?: boolean;
  /** its plain-chatbot comparison from the last clean warm (spec 29 step 5.4); null until one has run */
  comparison?: SampleComparison | null;
}

export interface SampleComparison {
  checkable: number;
  supported: number;
  ain_citations: number;
  ain_verified: number;
}

export interface Health {
  ok: boolean;
  llm_mode: "live" | "replay" | "fake";
  providers: Record<string, boolean>;
  corpus_sections: number;
  acts: number;
  dense_retrieval: boolean;
  /** false: this server cannot read a new photo, so Citizen reads it on the device (spec 28) */
  ocr?: boolean;
  /** the Council seats' startup check (live mode only; empty until it has run) */
  seats?: SeatHealth[];
}

export interface SeatHealth {
  role: string;
  name: string;
  /** provider/model */
  configured: string;
  /** null: nothing in the seat's chain answers, so it gives no opinion */
  using: string | null;
  /** the configured model's ping: a rate limit or outage is "unknown" */
  status?: "ok" | "gone" | "key_rejected" | "unknown";
  gone: string[];
  /** providers in the seat's chain that refused our key (401/403) */
  key_rejected?: string[];
  same_family_as: string[];
  warning: string;
}

export interface RouteInfo {
  provider: string;
  model: string;
  fallbacks: string[];
}

export interface EvalRow {
  document: string;
  risks_confirmed: number;
  adversary_risks: number;
  recall: number | null;
  precision: number | null;
  citation_validity: number | null;
  claims: number;
  dropped: number;
  /** e.g. "1/5": citations of the plain chatbot that the verifier supported */
  ablation_plain_supported: string | null;
  mode: "live" | "replay" | "fake";
}

/** GET /api/metrics: what the /docs page shows live. */
export interface Metrics {
  corpus: { sections: number; acts: number; by_pack: { pack: string; sections: number }[]; by_kind: Record<string, number>; countries: number };
  llm: { mode: Health["llm_mode"]; cache_entries: number | null; roles: (RouteInfo & { role: string; backup: RouteInfo | null })[] };
  mcp: { tools: string[]; http_enabled: boolean };
  eval: { source: string | null; results: EvalRow[] };
}

export interface Section {
  citation_id: string;
  act: string;
  act_en: string;
  act_key: string;
  section: string;
  heading: string;
  text: string;
  lang: string;
  url: string;
  source: string;
  retrieved_at: string;
  status: "in_force" | "amended" | "repealed";
  superseded_by: string | null;
  amendment_notes: string[];
  /** standard: a voluntary code such as the ILO fair-recruitment principles, not law;
   *  supervisory: an ILO Committee of Experts (CEACR) observation, interpretive and not binding */
  kind?: "law" | "standard" | "company_policy" | "supervisory";
}

export interface Claim {
  id: string;
  risk_id: string;
  proposition: string;
  citation_id: string;
  quote: string | null;
  origin: "playbook" | "adversary" | "critic" | "drafter" | "ablation" | "policy";
}

export interface Gate {
  gate: "existence" | "fidelity" | "entailment" | "currency";
  status: GateStatus;
  detail: string;
}

export type PersonaId = "happy" | "proud" | "gloomy";

export interface BenchOpinion {
  seat: string;
  model: string;
  persona: PersonaId | "";
  name: string;
  lens?: string; // Remedies | Text | Enforcement
  verdict: "supports" | "neutral" | "contradicts";
  severity: Severity;
  reasoning: string;
  revised: boolean;
  fallback?: boolean;
  /** why the seat's configured model did not answer, e.g. "key rejected" */
  fallback_reason?: string | null;
  /** replayed from a recorded answer of a model the seat no longer calls (spec 34.3b); not a fallback */
  recorded?: boolean;
}

export interface BenchResult {
  question: string;
  opinions: BenchOpinion[];
  majority_verdict: string;
  majority_severity: Severity;
  vote: string;
  agreement?: "unanimous" | "majority" | "split" | "no_quorum"; // on the verdict; no_quorum: fewer than two judges answered
  severity_range?: string | null; // "medium–high" when the judges are one notch apart
  majority_opinion: string;
  dissent: string | null;
  human_review: boolean;
  review_reason?: string | null;
  chairman_model: string;
  peer_review?: boolean; // false when the first opinions were unanimous and the review round was skipped
  same_family?: string[]; // judges whose answering models share a family after a fallback
  no_opinion?: string[]; // judges whose call failed on every route; they did not vote
  quorum?: boolean; // false: the single-judge check decided instead of the bench
}

export interface Verification {
  claim: Claim;
  gates: Gate[];
  verdict: Verdict;
  section: Section | null;
  bench: BenchResult | null;
  note: string | null;
}

export interface Risk {
  id: string;
  rule_id: string | null;
  /** policy: the contract breaks the employer's own policy */
  origin: "playbook" | "adversary" | "calculator" | "policy";
  category: string;
  title: L10n;
  severity: Severity;
  clause_ids: string[];
  finding: string;
  why_non_obvious: string;
  citizen_line: L10n;
  action: L10n;
  mitigation_clause: string;
  clash: string | null;
  claim_ids: string[];
  status: "confirmed" | "partial" | "dropped";
  confidence: number;
  bench: BenchResult | null;
}

export interface Clause {
  id: string;
  index: number;
  text: string;
}

export interface WageCalc {
  currency: string;
  promised: number;
  confirmed_by_user: boolean;
  deductions: { label: string; amount: number; per: string; months: number | null }[];
  monthly_deductions: number;
  net: number;
  pct_deducted: number;
  minimum_wage: number | null;
  minimum_wage_citation: string | null;
  below_minimum: boolean;
  shortfall: number;
  deduction_cap_pct: number | null;
  over_cap: boolean;
  cap_citation: string | null;
}

export interface CitizenCitation {
  name: L10n;
  status: "verified" | "partial";
  citation_id: string;
  url: string;
}

export type CardKind = "danger" | "todo" | "deadline" | "pay" | "policy";

export interface CitizenCard {
  kind: CardKind;
  title: L10n;
  big?: L10n | null;
  lines: L10n[];
  citations: CitizenCitation[];
}

export interface CitizenView {
  dangerCount: number;
  cards: CitizenCard[];
  letter: L10n;
}

export interface MemoIssue {
  risk_id: string;
  heading: string;
  issue: string;
  rule: string;
  application: string;
  conclusion: string;
  citation_ids: string[];
  mitigation_clause: string;
}

export interface Memo {
  title: string;
  prepared_for: string;
  executive_summary: string;
  summary_bn: string;
  jurisdiction_note: string;
  issues: MemoIssue[];
  caveats: string[];
}

export interface TraceEvent {
  t: number;
  type: string;
  agent: string | null;
  message: string;
  data: Record<string, unknown>;
}

/* The trace events that carry structured data for the live views (orchestrator.py, bench.py, llm.py). */
export type LiveEventData = {
  /** enough to draw a card before verification ends (spec 29 step 4.1) */
  risk_found: {
    risk_id: string; severity: Severity; origin: Risk["origin"]; clause_ids: string[];
    title_bn: string; citizen_line: L10n; category: string; agent_bn?: string;
  };
  /** one per legal claim as its 4 gates finish; `risk_id` ties it to its card ("P" for the procedural claims) */
  claim_verified: ClaimEventData;
  claim_partial: ClaimEventData;
  claim_dropped: ClaimEventData;
  /** one per judge as its opinion arrives; round 2 only when peer review really changed it */
  bench_opinion: { persona: PersonaId; verdict: BenchOpinion["verdict"]; severity: Severity; model: string; claim_id: string; round: 1 | 2 };
  /** sent once, before a wait of a second or more for pacing or a retry-after */
  rate_wait: { seconds: number; provider: string; model: string };
  /** spec 34.7: the file's name and the corpus size (law sections searchable) */
  start: { llm_mode: string; filename: string; corpus_sections: number };
  /** spec 34.7: the contract as the models see it, redacted ([KIND_N]), each clause capped */
  document: { clauses: { id: string; text: string }[]; truncated: boolean; identifiers: number };
  /** spec 34.7: the claims about to go through the gates, with the corpus's short label */
  claims_queued: { claims: { claim_id: string; risk_id: string; citation_id: string; label: string }[] };
};

export type ClaimEventData = {
  claim_id: string; risk_id: string; citation_id: string;
  gates: Partial<Record<"existence" | "fidelity" | "entailment" | "currency", GateStatus>>;
  agent_bn?: string;
};

/** every agent event carries a fixed Bangla name for the agent (orchestrator.AGENT_BN) */
export const agentBn = (e: TraceEvent): string | undefined => (typeof e.data.agent_bn === "string" ? e.data.agent_bn : undefined);

export type LiveEvent<K extends keyof LiveEventData> = Omit<TraceEvent, "type" | "data"> & { type: K; data: LiveEventData[K] };

export const isLiveEvent = <K extends keyof LiveEventData>(e: TraceEvent, type: K): e is LiveEvent<K> => e.type === type;

export interface PackDecision {
  pack: string;
  label: string;
  reason: string;
}

export interface OutboundCall {
  agent: string;
  role: string;
  provider: string;
  model: string;
  chars: number;
  cached: boolean;
  /** answered by a backup provider or a fallback model, not the configured primary */
  fallback?: boolean;
  /** why: "key rejected", "model gone", "rate limited", "too slow", "daily quota used up"… */
  fallback_reason?: string | null;
  /** replayed from a recorded answer of a model the role no longer calls (spec 34.3b); not a fallback */
  recorded?: boolean;
}

export interface PrivacyReceipt {
  redactions: { placeholder: string; kind: string }[];
  counts: Record<string, number>;
  redacted_text: string;
  image_left_device: boolean;
  outbound_calls: OutboundCall[];
  pii_leaks_blocked: number;
}

export interface AblationRow {
  risk: string;
  cited: string;
  claim: string;
  citation_id: string | null;
  /** since spec 29 step 2.2: supported · wrong · fabricated · outside_corpus; a stored comparison keeps the older outcomes */
  outcome: "supported" | "wrong" | "fabricated" | "outside_corpus" | "unsupported" | "unresolvable" | "repealed" | "inapplicable";
  why?: "repealed" | "wrong_regime" | "not_supported";
  detail: string;
}

export interface Ablation {
  plain_model: string;
  plain_answer: string;
  citations_found: number;
  resolvable: number;
  supported: number;
  wrong: number;
  fabricated: number;
  outside_corpus: number;
  checkable: number;
  rows: AblationRow[];
  ain_citations: number;
  ain_verified: number;
}

export interface Stats {
  clauses: number;
  risks_found: number;
  risks_confirmed: number;
  claims: number;
  verified: number;
  partial: number;
  dropped: number;
  llm_calls: number;
  seconds: number;
}

/** The country where the job is (backend/ain/countries.yaml). */
export interface Destination {
  /** null: a country whose labour law is not in the corpus yet */
  code: string | null;
  name: L10n;
  /** possessive, e.g. "Saudi Arabia's" / "সৌদি আরবের" */
  of: L10n | null;
  supported: boolean;
  /** label of the country's law pack */
  law: string | null;
  /** a domestic-work contract: the law that governs it instead of the general labour law (spec 33 step 1.2) */
  regime?: L10n | null;
  /** where the worker can get help in that country */
  help: L10n | null;
}

export interface DocumentInfo {
  name: string;
  source_kind: string;
  text: string;
  clauses: Clause[];
  ocr_used: boolean;
  ocr_confidence: number | null;
  /** "tesseract" = the photo was read on the device (spec 28) */
  ocr_engine?: "easyocr" | "tesseract" | null;
  pages: number;
}

/** One line read from a photo, confidence 0..1 (the lowest word on the line). */
export interface OcrLine {
  text: string;
  conf: number;
}

/* ---------------------------------------------------------------- Four Ledgers (backend/ain/models.py, spec 19 + 20) */

export type Party = "worker" | "employer" | "agency";

/** 1 `per` = `value` `currency`, only ever typed by the user. */
export interface ExchangeRate {
  currency: string;
  per: string;
  value: number;
  source?: "user-entered";
}

/** What the worker was told, as structured fields. */
export interface Promises {
  salary_amount?: number | null;
  salary_currency?: string | null;
  no_deductions?: boolean | null;
  recruitment_cost_paid?: number | null;
  recruitment_cost_currency?: string | null;
  hours_per_day?: number | null;
  ticket_paid_by?: Party | null;
  passport_kept_by?: Party | null;
  contract_months?: number | null;
  said_on?: string | null;
  note?: string;
  exchange_rate?: ExchangeRate | null;
}

export interface LedgerCell {
  value: L10n;
  amount: number | null;
  currency: string | null;
  party?: Party | null;
  clause_id: string | null;
  source: "worker" | "contract" | "payslip" | "law";
  confirmed_by_user?: boolean;
}

export type LawStatus = "verified" | "partial" | "not_verified" | "none";
export type RiskStatus = "verified" | "partial" | "not_verified" | "not_verified_yet";

export interface LawCell {
  status: LawStatus;
  citation_ids: string[];
  risk_id: string | null;
  proposition: string;
  title?: L10n | null;
}

export interface Mismatch {
  type: "said_vs_paper" | "paper_vs_law" | "paid_vs_paper";
  detail: L10n;
  risk_id: string | null;
  risk_status?: RiskStatus | null;
  title?: L10n | null;
  citation_ids?: string[];
}

export interface LedgerRow {
  term: string;
  said: LedgerCell | null;
  paper: LedgerCell | null;
  /** always null until payslips exist */
  paid: LedgerCell | null;
  law: LawCell;
  mismatches: Mismatch[];
  severity: Severity | null;
  risk_id: string | null;
}

export interface ClaimLine {
  label: L10n;
  amount: number;
  currency: string;
  citation_id: string;
  risk_id: string;
  basis: "projected" | "accrued";
  months: number | null;
  source: string;
}

export interface ContractTerm {
  months: number;
  source: "user" | "contract" | "worker";
  clause_id: string | null;
  label: L10n;
}

export interface ClaimProjection {
  lines: ClaimLine[];
  term?: ContractTerm | null;
  projected_total: number;
  accrued_total: number | null;
  currency: string | null;
  label: L10n;
}

export interface PromiseGap {
  monthly: number;
  months: number;
  total: number;
  currency: string;
  label: L10n;
}

export interface NetStep {
  from_month: number;
  to_month: number | null;
  net: number;
}

export interface BreakEven {
  months: number | null;
  cost: number | null;
  monthly_net: number | null;
  currency: string | null;
  rate: ExchangeRate | null;
  steps: NetStep[];
  horizon_months: number | null;
  earned_back: number | null;
  is_minimum: boolean;
  assumption: L10n | null;
  note: L10n | null;
}

export interface FourLedgers {
  promises: Promises | null;
  rows: LedgerRow[];
  claim_projection: ClaimProjection;
  pending_risks: Risk[];
  pending_claims: Claim[];
  promise_gap: PromiseGap | null;
  break_even: BreakEven | null;
  memo_includes_promises: boolean;
}

export interface AnalysisResult {
  job_id: string;
  llm_mode: string;
  document: DocumentInfo;
  /** the employer's own policy, when one was added (redacted like the contract) */
  policy?: DocumentInfo | null;
  facts: Record<string, unknown>;
  /** absent on results saved before destination countries existed */
  destination?: Destination | null;
  /** scope_note: set when the document is outside Jukti's niche (no employment or migration terms) */
  /** regime_note: a domestic-work contract's governing law (or that we lack it), with the authority's explainer link */
  route: { packs: PackDecision[]; excluded: PackDecision[]; scope_note?: L10n | null; regime_note?: L10n | null; regime_link?: string | null };
  risks: Risk[];
  ledger: Verification[];
  wage: WageCalc | null;
  memo: Memo;
  citizen: CitizenView;
  privacy: PrivacyReceipt;
  trace: TraceEvent[];
  stats: Stats;
  ablation: Ablation | null;
  /** Four Ledgers: absent with the flag off and on older results. `ledger` above is the citation ledger. */
  four_ledgers?: FourLedgers | null;
  /** what the run could not check, e.g. after an outage; empty when it checked everything, absent on older results */
  unfinished?: L10n[];
  /** every cited section's name in Bangla and English (computed by the backend) */
  citation_names?: Record<string, L10n>;
  /** the same sections' short names for the Case Desk's law cell, "OEMA 2013 · s.31" (spec 29 step 3.1) */
  citation_short?: Record<string, L10n>;
  /** for each cited international instrument, whether Bangladesh and the destination ratified it (spec 29 step 2.1) */
  ratification?: Record<string, Ratification>;
  /** the last re-check after a law change (spec 32), unix seconds; the memo and Citizen view are older than it */
  reverified_at?: number | null;
  reverified_claims?: string[];
}

/** A section this analysis cites that changed since its check (spec 32). Empty while `alerts.enabled` is off.
    corpus: our rebuilt corpus differs; upstream: bdlaws changed, our copy not yet; demo_*: the labelled s.46 demo. */
export interface LawChange {
  citation_id: string;
  source: "corpus" | "upstream" | "demo_rebuilt" | "demo_simulated";
  detected_at: number;
  name: L10n;
}

export interface LawDiff {
  /** the section as the gates saw it (the saved snapshot) */
  old: Section;
  /** today's corpus record, null if it is gone */
  new: Section | null;
  sources: LawChange["source"][];
}

export interface PartyRatification {
  country: string;
  name: L10n;
  /** bound today: ratified, and in force for that country */
  ratified: boolean;
  date: string | null;
  /** ratified, but binding only from this later date (spec 29 step 2.4) */
  in_force?: string | null;
}

export interface Ratification {
  instrument: string;
  title: string;
  url: string;
  parties: PartyRatification[];
  /** neither party ratified it: an international standard, not binding law here */
  persuasive: boolean;
  note: L10n;
}

export interface CouncilMember {
  id: PersonaId;
  name: string;
  title: string;
  tagline: string;
  seat: string;
  model: string;
  lens?: string;
}

export interface ChatTurn {
  speaker: "user" | PersonaId;
  text: string;
}

export type CouncilLanguage = "en" | "bn";

/** What moved a member: a section or a contract clause new to them, with a quote checked against its text. */
export interface ChangedBecause {
  citation_id: string | null;
  clause_id: string | null;
  quote: string;
  label: string;
  url: string;
  /** false: a section retrieved for round 2, not put through the four gates for this risk */
  verified: boolean;
}

export interface CouncilReply {
  member: PersonaId;
  name: string;
  model: string;
  text: string;
  citations: string[];
  /** one-line stance shown as the reply's headline */
  position: string;
  confidence: "high" | "medium" | "low";
  /** 1 = first answer, 2 = response to colleagues during deliberation */
  round: number;
  revised: boolean;
  responds_to: PersonaId | null;
  /** set when a risk is in focus */
  severity?: Severity | null;
  /** risk in focus: does this member uphold the risk's finding? */
  verdict?: "supports" | "rejects" | null;
  /** whole contract: this member's overall advice */
  stance?: "sign" | "renegotiate" | "do_not_sign" | null;
  clause_ids?: string[];
  /** round 2, decided in code: evidence = new verified law; pressure = shown, but round 1 stands; null = no change of view */
  flip_basis?: "evidence" | "pressure" | null;
  /** round 2, decided in code: declared a revision, but no rating changed. Not a flip, and round 1's position stands */
  restated?: boolean;
  /** only on an evidence revision */
  changed_because?: ChangedBecause | null;
  /** why a pressure revision does not count */
  flip_note?: string;
}

/** What a member's vote counts as, computed by the backend. */
export interface CouncilVote {
  member: PersonaId;
  severity: Severity | null;
  verdict: CouncilReply["verdict"];
  stance: CouncilReply["stance"];
  position: string;
  flip_basis: CouncilReply["flip_basis"];
}

export interface CouncilChatBody {
  message: string;
  members: PersonaId[];
  risk_id?: string | null;
  history?: ChatTurn[];
  language?: CouncilLanguage;
}

export interface CouncilDeliberateBody {
  message: string;
  replies: CouncilReply[];
  risk_id?: string | null;
  history?: ChatTurn[];
  language?: CouncilLanguage;
}

export interface CouncilRuling {
  agreement: "unanimous" | "majority" | "split";
  consensus: string;
  disagreements: { point: string; members: PersonaId[] }[];
  next_step: string;
  citations: string[];
  model: string;
  votes?: CouncilVote[];
}

/** GET /api/coverage (spec 33 step 0.1): what law, rule cells and samples each destination has. Counts only. */
export type CoverageCell =
  | { status: "ok"; anchors: string[] }
  | { status: "n/a"; reason: string; source?: string; checked?: string }
  | { status: "missing"; reason?: string };

export interface CoverageDestination {
  code: string;
  name: L10n;
  pack: string;
  law: string;
  sections: number;
  amended: number;
  cells: Record<string, CoverageCell>;
  samples: string[];
  gold: string[];
}

export interface Coverage {
  rules: { id: string; flag: string | null }[];
  destinations: CoverageDestination[];
  bangladesh: { sections: number; acts: { act_key: string; act: string; sections: number }[]; samples: string[]; gold: string[] };
  other: Record<string, number>;
  totals: {
    sections: number;
    bangladesh_sections: number;
    destination_sections: number;
    other_sections: number;
    cells: number;
    cells_ok: number;
    cells_na: number;
    cells_missing: number;
    samples: number;
    gold_docs: number;
  };
}

export interface Me {
  /** guest = this device only (no signup, kept 7 days); account = signed in */
  kind: "guest" | "account" | null;
  email: string | null;
}

export interface JobSummary {
  job_id: string;
  name: string;
  /** unix seconds */
  created_at: number;
  /** cited sections changed since the check (spec 32); 0 while alerts are off */
  law_changed?: number;
}

/** The backend answered 401: there is no signed-in account for this request. */
export class AuthError extends Error {}

/** Any other error answer. The message stays "<status>: <detail>" (callers strip the prefix); `code` is what the
    screens map to a message and a next action (lib/errors.ts, spec 29 step 1.4). */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly code: "unsupported_type" | "too_large" | "busy" | "not_found" | "failed";

  constructor(status: number, detail: string) {
    super(`${status}: ${detail}`);
    this.status = status;
    this.detail = detail;
    this.code =
      status === 415 ? "unsupported_type"
      : status === 413 ? "too_large"
      : status === 429 || status === 502 || status === 503 || status === 504 ? "busy"
      : status === 404 ? "not_found"
      : "failed";
  }
}

/** The request never reached the server, or its answer never came back. Browsers word this their own way ("Failed to
 *  fetch", "Load failed", "NetworkError when attempting…"), so it has a class instead of a text to look for (spec 36). */
export class OfflineError extends Error {
  constructor() {
    super("offline");
  }
}

/** Nobody is answering for the app: no connection, or a proxy answered in its place. Railway's free plan sleeps when
 *  idle and the first request can get a 502, so this is worth asking again; a 4xx never is. */
export const serverAway = (e: unknown) => e instanceof OfflineError || (e instanceof ApiError && e.status >= 500);

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : (body.detail?.[0]?.msg ?? detail);
    } catch {
      /* not JSON */
    }
    if (res.status === 401) throw new AuthError(detail);
    throw new ApiError(res.status, detail);
  }
  return res.json().catch(() => {
    throw new OfflineError(); // the connection dropped half way through the body
  }) as Promise<T>;
}

/** Every request carries the session cookie. It is HttpOnly and set by the backend, so page scripts never see it. */
const call = (path: string, init?: RequestInit) =>
  fetch(`${API_URL}${path}`, { credentials: "include", ...init }).catch(() => {
    throw new OfflineError();
  });

const post = (path: string, body?: unknown) =>
  call(path, body === undefined ? { method: "POST" } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => call("/api/health").then((r) => json<Health>(r)),
  metrics: () => call("/api/metrics").then((r) => json<Metrics>(r)),
  samples: () => call("/api/samples").then((r) => json<Sample[]>(r)),
  countries: () => call("/api/countries").then((r) => json<Destination[]>(r)),
  coverage: () => call("/api/coverage").then((r) => json<Coverage>(r)),
  analyzeSample(sampleId: string) {
    const form = new FormData();
    form.append("sample_id", sampleId);
    return call("/api/analyze", { method: "POST", body: form }).then((r) => json<{ job_id: string; name: string }>(r));
  },
  /** `destination` (a country code) overrides the detected country; `policy` is the employer's own policy or handbook. */
  analyzeFile(file: File, destination?: string | null, policy?: File | null) {
    const form = new FormData();
    form.append("file", file);
    if (destination) form.append("destination_country", destination);
    if (policy) form.append("policy", policy);
    return call("/api/analyze", { method: "POST", body: form }).then((r) => json<{ job_id: string; name: string }>(r));
  },
  /** A photo read on the device (spec 28): only its lines go to the server, never the image. */
  analyzeOcrLines(lines: OcrLine[], name: string, destination?: string | null, policy?: File | null) {
    const form = new FormData();
    form.append("ocr_lines", JSON.stringify(lines));
    form.append("ocr_name", name);
    if (destination) form.append("destination_country", destination);
    if (policy) form.append("policy", policy);
    return call("/api/analyze", { method: "POST", body: form }).then((r) => json<{ job_id: string; name: string }>(r));
  },
  confirm: (jobId: string, value: string) => post(`/api/jobs/${jobId}/confirm`, { field: "salary", value }).then((r) => json<{ ok: boolean; value: number }>(r)),
  status: (jobId: string) =>
    call(`/api/jobs/${jobId}`).then((r) => json<{ status: string; error: string | null; error_code?: string | null; law_changed?: LawChange[] }>(r)),
  /** Law-change alerts (spec 32), 404 while `alerts.enabled` is off. `reverify` runs the 4 gates on the touched claims. */
  lawDiff: (jobId: string, citationId: string) => call(`/api/jobs/${jobId}/law-diff/${encodeURIComponent(citationId)}`).then((r) => json<LawDiff>(r)),
  reverify: (jobId: string) => post(`/api/jobs/${jobId}/reverify`).then((r) => json<AnalysisResult>(r)),
  result: (jobId: string) => call(`/api/jobs/${jobId}/result`).then((r) => json<AnalysisResult>(r)),
  ablation: (jobId: string) => post(`/api/jobs/${jobId}/ablation`).then((r) => json<Ablation>(r)),
  council: () => call("/api/council").then((r) => json<CouncilMember[]>(r)),
  councilChat: (jobId: string, body: CouncilChatBody) => post(`/api/jobs/${jobId}/council/chat`, body).then((r) => json<{ replies: CouncilReply[] }>(r)),
  councilDeliberate: (jobId: string, body: CouncilDeliberateBody) =>
    post(`/api/jobs/${jobId}/council/deliberate`, body).then((r) => json<{ rebuttals: CouncilReply[]; ruling: CouncilRuling }>(r)),
  /** Four Ledgers, 404 while `ledger.enabled` is off. `promises` and `confirmTerm` make no model call; `verifyPromises` runs the 4 gates. */
  promises: (jobId: string, body: Promises) => post(`/api/jobs/${jobId}/promises`, body).then((r) => json<FourLedgers>(r)),
  verifyPromises: (jobId: string) => post(`/api/jobs/${jobId}/promises/verify`).then((r) => json<FourLedgers>(r)),
  confirmTerm: (jobId: string, months: number) => post(`/api/jobs/${jobId}/term`, { months }).then((r) => json<FourLedgers>(r)),
  memoUrl: (jobId: string) => `${API_URL}/api/jobs/${jobId}/memo.docx`,
  eventsUrl: (jobId: string) => `${API_URL}/api/jobs/${jobId}/events`,

  me: () => call("/api/auth/me").then((r) => json<Me>(r)),
  signup: (email: string, password: string) => post("/api/auth/signup", { email, password }).then((r) => json<Me>(r)),
  login: (email: string, password: string) => post("/api/auth/login", { email, password }).then((r) => json<Me>(r)),
  logout: () => post("/api/auth/logout").then((r) => json<{ ok: boolean }>(r)),
  deleteAccount: () => call("/api/auth/me", { method: "DELETE" }).then((r) => json<{ ok: boolean }>(r)),
  jobs: () => call("/api/jobs").then((r) => json<JobSummary[]>(r)),
  deleteJob: (jobId: string) => call(`/api/jobs/${jobId}`, { method: "DELETE" }).then((r) => json<{ ok: boolean }>(r)),
};

/** pauses between two tries while the server wakes up: about a minute in all */
export const WAKE_PAUSES = [1000, 2000, 3000, 4000, ...Array<number>(10).fill(5000)];

/** Send it; if nobody answers, wait until the server is up and send it once more. */
export async function sendAwake<T>(send: () => Promise<T>, onWaking: () => void): Promise<T> {
  try {
    return await send();
  } catch (e) {
    if (!serverAway(e) || !navigator.onLine) throw e;
    onWaking();
    for (const pause of WAKE_PAUSES) {
      const up = await api.health().then(
        () => true,
        () => false,
      );
      if (up) return send();
      await new Promise((r) => setTimeout(r, pause));
    }
    throw e;
  }
}
