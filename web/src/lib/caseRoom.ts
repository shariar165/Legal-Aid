/* The Case Room (spec 34.7): what Counsel's running screen draws, read from the SSE trace alone.
 *
 * Pure functions over the events, like liveRun.ts. Only type imports, so `node --experimental-strip-types` can run
 * this file as is (web/scripts/check/case_room.test.mjs). Every sentence here is a fixed template filled with our
 * own data: never a model id and never a model's own words (an Adversary risk title is model text). */

import type { GateStatus, PersonaId, Severity, TraceEvent } from "./api";

/* ------------------------------------------------------------------ header chips */

export type QueueChip = { kind: "next"; provider: string; seconds: number } | { kind: "waiting"; count: number; model: string };

const PROVIDER_NAME: Record<string, string> = { groq: "Groq", openrouter: "OpenRouter" };
export const providerName = (p: string) => PROVIDER_NAME[p] ?? p;
/** "openai/gpt-oss-120b" -> "gpt-oss-120b" */
export const shortModel = (m: string) => m.split("/").pop() || m;

/** The free-tier queue from `rate_wait`. `nowT` is the time on the run's own clock (seconds since it started, like
 * an event's `t`). A wait is open while `t + seconds > nowT`; two or more open on one model read as a queue. */
export function queueChip(events: TraceEvent[], nowT: number): QueueChip | null {
  const open = events.filter((e) => e.type === "rate_wait" && e.t + Number(e.data.seconds ?? 0) > nowT);
  if (!open.length) return null;
  const byModel = new Map<string, number>();
  for (const e of open) byModel.set(String(e.data.model ?? ""), (byModel.get(String(e.data.model ?? "")) ?? 0) + 1);
  const [model, count] = [...byModel.entries()].sort((a, b) => b[1] - a[1])[0];
  if (count >= 2) return { kind: "waiting", count, model: shortModel(model) };
  const last = open[open.length - 1];
  return { kind: "next", provider: providerName(String(last.data.provider ?? "")), seconds: Math.max(1, Math.ceil(last.t + Number(last.data.seconds) - nowT)) };
}

export function queueText(q: QueueChip): string {
  return q.kind === "next" ? `Free-tier queue · next ${q.provider} call in ${q.seconds} s` : `${q.count} calls waiting on ${q.model}`;
}

/** "From cache: 104 of 106 answers", when a sample replays; null when no answer came from the cache. */
export function cacheChip(events: TraceEvent[]): { cached: number; total: number } | null {
  const calls = events.filter((e) => e.type === "llm_call");
  const cached = calls.filter((e) => e.data.cached === true).length;
  return cached ? { cached, total: calls.length } : null;
}

/** m:ss */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/* ------------------------------------------------------------------ claims and their gates */

export type GateKey = "existence" | "fidelity" | "entailment" | "currency";
export const GATE_KEYS: GateKey[] = ["existence", "fidelity", "entailment", "currency"];
export const GATE_HEAD: Record<GateKey, { short: string; what: string }> = {
  existence: { short: "G1", what: "exists & applies" },
  fidelity: { short: "G2", what: "quote matches" },
  entailment: { short: "G3", what: "law supports it" },
  currency: { short: "G4", what: "still in force" },
};
/** why a claim stopped at a gate: fixed sentences, one per gate */
export const GATE_REASON: Record<GateKey, string> = {
  existence: "not found, or does not apply to this contract",
  fidelity: "the quote does not match the statute's text",
  entailment: "the law does not say what the claim says",
  currency: "no longer in force",
};

export type CellState = GateStatus | "pending";
export type RowState = "checking" | "bench" | "verified" | "partial" | "dropped";

export interface ClaimRow {
  claimId: string;
  riskId: string;
  citationId: string;
  /** the corpus's short name ("Contract Act 1872 · s.27"), else the citation id */
  label: string;
  state: RowState;
  gates: Record<GateKey, CellState>;
  failedGate: GateKey | null;
}

const VERDICT_EVENT: Record<string, RowState> = { claim_verified: "verified", claim_partial: "partial", claim_dropped: "dropped" };
const pendingGates = (): Record<GateKey, CellState> => ({ existence: "pending", fidelity: "pending", entailment: "pending", currency: "pending" });

/** One row per claim: queued by `claims_queued`, filled by its `claim_*` event (the Critic's re-check of a dropped
 * claim comes under the same id and replaces it), and "bench" while the Virtual Bench sits on it. */
export function claimRows(events: TraceEvent[]): ClaimRow[] {
  const rows = new Map<string, ClaimRow>();
  const labels = new Map<string, string>();
  for (const e of events) {
    if (e.type === "claims_queued") {
      for (const c of (e.data.claims as { claim_id: string; risk_id: string; citation_id: string; label: string }[]) ?? []) {
        labels.set(c.citation_id, c.label);
        if (!rows.has(c.claim_id)) {
          rows.set(c.claim_id, { claimId: c.claim_id, riskId: c.risk_id, citationId: c.citation_id, label: c.label, state: "checking", gates: pendingGates(), failedGate: null });
        }
      }
    }
    const verdict = VERDICT_EVENT[e.type];
    if (verdict) {
      const d = e.data as { claim_id: string; risk_id: string; citation_id: string; gates?: Partial<Record<GateKey, GateStatus>> };
      if (d.risk_id === "P") continue;
      const gates = pendingGates();
      for (const g of GATE_KEYS) gates[g] = d.gates?.[g] ?? "skip";
      rows.set(d.claim_id, {
        claimId: d.claim_id,
        riskId: d.risk_id,
        citationId: d.citation_id,
        label: labels.get(d.citation_id) ?? rows.get(d.claim_id)?.label ?? d.citation_id,
        state: verdict,
        gates,
        failedGate: verdict === "dropped" ? (GATE_KEYS.find((g) => gates[g] === "fail") ?? null) : null,
      });
    }
    if (e.type === "bench_opinion") {
      const r = rows.get(String(e.data.claim_id));
      if (r && r.state === "checking") r.state = "bench";
    }
  }
  return [...rows.values()];
}

/* ------------------------------------------------------------------ held back */

export type HeldBack = { kind: "gate"; gate: GateKey; label: string; reason: string } | { kind: "blocked"; label: string; reason: string };

export function heldBack(events: TraceEvent[]): HeldBack[] {
  const out: HeldBack[] = [];
  for (const r of claimRows(events)) {
    if (r.state === "dropped") {
      const gate = r.failedGate ?? "existence";
      out.push({ kind: "gate", gate, label: r.label, reason: GATE_REASON[gate] });
    }
  }
  for (const e of events) {
    // the Adversary named a law that search never returned: its name read from the id (the server's naming, else the
    // id itself) is shown as the evidence, the reason is ours
    if (e.type === "citation_rejected") {
      out.push({ kind: "blocked", label: String(e.data.label ?? e.data.citation_id ?? ""), reason: "cited from memory, not found by search" });
    }
  }
  return out;
}

/* ------------------------------------------------------------------ the bench */

/** the judges' names, as in Council.tsx (FALLBACK) */
export const JUDGE_NAME: Record<PersonaId, string> = { happy: "Sunny", proud: "Regal", gloomy: "Grey" };
export const JUDGES: PersonaId[] = ["happy", "proud", "gloomy"];
type Verdict = "supports" | "neutral" | "contradicts";
export interface Vote {
  verdict: Verdict;
  severity: Severity;
}
export interface BenchCard {
  claimId: string;
  label: string;
  votes: Partial<Record<PersonaId, Vote>>;
  /** the ruling is in */
  done: boolean;
}

/** the claim the bench sat on most recently, and each judge's vote so far (a round-2 change replaces round 1) */
export function benchCard(events: TraceEvent[]): BenchCard | null {
  const opinions = events.filter((e) => e.type === "bench_opinion");
  if (!opinions.length) return null;
  const claimId = String(opinions[opinions.length - 1].data.claim_id);
  const votes: BenchCard["votes"] = {};
  for (const e of opinions) {
    if (e.data.claim_id === claimId) votes[e.data.persona as PersonaId] = { verdict: e.data.verdict as Verdict, severity: e.data.severity as Severity };
  }
  const row = claimRows(events).find((r) => r.claimId === claimId);
  const done = events.some((e) => e.type === "bench_ruling" && e.data.claim_id === claimId);
  return { claimId, label: row?.label ?? "", votes, done };
}

/* ------------------------------------------------------------------ counts */

export interface Counts {
  clauses: number | null;
  identifiers: number | null;
  sections: number | null;
  risks: number;
  claimsDone: number;
  claimsTotal: number;
  invented: number;
}

export function counts(events: TraceEvent[]): Counts {
  let clauses: number | null = null;
  let identifiers: number | null = null;
  let sections: number | null = null;
  const risks = new Set<string>();
  let invented = 0;
  for (const e of events) {
    if (e.type === "start" && typeof e.data.corpus_sections === "number") sections = e.data.corpus_sections;
    if (e.type === "agent_done" && e.agent === "Ingestion" && typeof e.data.clauses === "number") clauses = e.data.clauses;
    if (e.type === "document" && typeof e.data.identifiers === "number") identifiers = e.data.identifiers;
    if (e.type === "risk_found") risks.add(String(e.data.risk_id));
    if (e.type === "citation_rejected") invented += 1;
  }
  const rows = claimRows(events);
  const done = rows.filter((r) => r.state !== "checking" && r.state !== "bench").length;
  return { clauses, identifiers, sections, risks: risks.size, claimsDone: done, claimsTotal: rows.length, invented };
}

/* ------------------------------------------------------------------ the contract */

/** the highest severity raised on each clause so far */
export function clauseMarks(events: TraceEvent[]): Record<string, Severity> {
  const rank: Record<Severity, number> = { critical: 0, high: 1, medium: 2, low: 3 };
  const out: Record<string, Severity> = {};
  for (const e of events) {
    if (e.type !== "risk_found") continue;
    const sev = e.data.severity as Severity;
    for (const id of (e.data.clause_ids as string[]) ?? []) {
      if (!out[id] || rank[sev] < rank[out[id]]) out[id] = sev;
    }
  }
  return out;
}

export type Piece = { text: string } | { kind: string };
const PLACEHOLDER = /\[([A-Z]+)_\d+\]/g;
/** what a screen reader hears for each placeholder */
export const KIND_WORD: Record<string, string> = {
  EMAIL: "email address", PHONE: "phone number", PASSPORT: "passport number", NID: "national ID number", ACCOUNT: "account number",
  DOB: "date of birth", ADDRESS: "address", NAME: "name",
};

/** a redacted clause, split into its text and its placeholders */
export function pieces(text: string): Piece[] {
  const out: Piece[] = [];
  let at = 0;
  for (const m of text.matchAll(PLACEHOLDER)) {
    if (m.index! > at) out.push({ text: text.slice(at, m.index) });
    out.push({ kind: m[1] });
    at = m.index! + m[0].length;
  }
  if (at < text.length) out.push({ text: text.slice(at) });
  return out;
}

/* ------------------------------------------------------------------ "Latest" */

export interface Line {
  t: number;
  who: string;
  what: string;
}

const SEV_WORD: Record<Severity, string> = { critical: "critical", high: "high", medium: "medium", low: "low" };
const VOTE_WORD: Record<Verdict, string> = { supports: "supports", neutral: "is neutral", contradicts: "disagrees" };
const WHO: Record<string, string> = {
  Ingestion: "Ingestion", "PII Shield": "PII Shield", "Jurisdiction Router": "Router", "Risk Analyst": "Risk Analyst",
  "Adversarial Counsel": "Adversary", "Wage Calculator": "Wage Calc", "Citation Verifier": "Verifier", Critic: "Critic",
  "Memo Drafter": "Memo Drafter", "Policy Check": "Policy check",
};
const who = (agent: string | null) => (agent ? (WHO[agent.split(" · ")[0]] ?? agent.split(" · ")[0]) : "Jukti");

/** Human sentences from the events, newest first. The numbers come from event data, the words from here. */
export function latest(events: TraceEvent[]): Line[] {
  const labels = new Map<string, string>();
  const lines: Line[] = [];
  const add = (e: TraceEvent, w: string, what: string) => lines.push({ t: e.t, who: w, what });
  for (const e of events) {
    const d = e.data;
    if (e.type === "claims_queued") for (const c of (d.claims as { citation_id: string; label: string }[]) ?? []) labels.set(c.citation_id, c.label);
    switch (e.type) {
      case "agent_done": {
        const base = e.agent?.split(" · ")[0];
        if (base === "Ingestion" && typeof d.clauses === "number") add(e, "Ingestion", `read ${d.clauses} clauses`);
        else if (base === "PII Shield" && d.counts) add(e, "PII Shield", `${Object.values(d.counts as Record<string, number>).reduce((a, b) => a + b, 0)} identifiers hidden`);
        else if (base === "Jurisdiction Router" && Array.isArray(d.packs)) add(e, "Router", `chose ${d.packs.length} law pack${d.packs.length === 1 ? "" : "s"}`);
        else if (base === "Wage Calculator") add(e, "Wage Calc", typeof d.net === "number" ? `take-home pay worked out (${d.pct_deducted}% deducted)` : "no salary terms to compute");
        else if (base === "Citation Verifier") add(e, "Verifier", "every claim has been through the gates");
        else if (base === "Critic") add(e, "Critic", "re-checked the dropped claims");
        else if (base === "Memo Drafter") add(e, "Memo Drafter", "memo written");
        break;
      }
      case "risk_found":
        add(e, who(e.agent), `found a ${SEV_WORD[d.severity as Severity] ?? ""} risk`);
        break;
      case "claim_verified":
      case "claim_partial":
      case "claim_dropped": {
        if (d.risk_id === "P") break;
        const label = labels.get(String(d.citation_id)) ?? String(d.citation_id);
        const gates = (d.gates ?? {}) as Partial<Record<GateKey, GateStatus>>;
        const passed = GATE_KEYS.filter((g) => gates[g] === "pass").length;
        const failed = GATE_KEYS.find((g) => gates[g] === "fail");
        add(e, "Verifier",
          e.type === "claim_dropped" ? `${label} held back at ${failed ? GATE_HEAD[failed].short : "the gates"}`
            : e.type === "claim_partial" ? `${label} partly supported` : `${label} passed ${passed} of 4`);
        break;
      }
      case "bench_opinion": {
        const name = JUDGE_NAME[d.persona as PersonaId] ?? "A judge";
        add(e, "Bench", `${name} ${VOTE_WORD[d.verdict as Verdict] ?? "voted"}, rates it ${SEV_WORD[d.severity as Severity] ?? ""}`.trim());
        break;
      }
      case "citation_rejected":
        add(e, "Adversary", "blocked an invented citation");
        break;
      case "rate_wait":
        add(e, "Queue", `waiting ${Number(d.seconds)} s for ${providerName(String(d.provider ?? ""))}'s free tier`);
        break;
    }
  }
  return lines.reverse();
}

/* ------------------------------------------------------------------ the live region */

/** One line for the polite live region; it only changes when a count a person cares about does. */
export function summaryLine(events: TraceEvent[]): string {
  const c = counts(events);
  const done = events.some((e) => e.type === "done");
  if (done) return "Analysis complete.";
  const parts: string[] = [];
  if (c.clauses !== null) parts.push(`${c.clauses} clauses read`);
  if (c.risks) parts.push(`${c.risks} risks found`);
  if (c.claimsTotal) parts.push(`${c.claimsDone} of ${c.claimsTotal} legal claims checked`);
  const bench = benchCard(events);
  if (bench && !bench.done) parts.push("the bench is voting");
  return parts.length ? parts.join(" · ") : "Starting the analysis.";
}
