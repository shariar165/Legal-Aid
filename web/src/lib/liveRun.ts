/* What a running analysis looks like so far, read from its SSE trace alone (spec 29 steps 4.3 and 4.4).
 *
 * Pure functions over the events, so Counsel and Citizen draw the same run the same way: which agent is working,
 * which risks have been found and how their legal claims fared, and an estimate of the time left. Nothing here
 * waits for the final result. */

import { isLiveEvent, type ClaimEventData, type GateStatus, type Severity, type TraceEvent } from "./api";
import type { L10n } from "./citizen/i18n";

/* ------------------------------------------------------------------ agents */

export type LaneId =
  | "Ingestion"
  | "PII Shield"
  | "Jurisdiction Router"
  | "Risk Analyst"
  | "Adversarial Counsel"
  | "Wage Calculator"
  | "Citation Verifier"
  | "Virtual Bench"
  | "Critic"
  | "Memo Drafter";

/** The pipeline in stages; the agents of one stage work side by side. */
export const LANE_STAGES: LaneId[][] = [
  ["Ingestion"],
  ["PII Shield"],
  ["Jurisdiction Router"],
  ["Risk Analyst", "Adversarial Counsel", "Wage Calculator"],
  ["Citation Verifier"],
  ["Virtual Bench"],
  ["Critic"],
  ["Memo Drafter"],
];

export const LANE_LABEL: Record<LaneId, L10n> = {
  Ingestion: { en: "Ingestion", bn: "নথি পড়া" },
  "PII Shield": { en: "PII Shield", bn: "ব্যক্তিগত তথ্য সুরক্ষা" },
  "Jurisdiction Router": { en: "Jurisdiction Router", bn: "প্রযোজ্য আইন নির্বাচন" },
  "Risk Analyst": { en: "Risk Analyst", bn: "ঝুঁকি বিশ্লেষণ" },
  "Adversarial Counsel": { en: "Adversary", bn: "বিপক্ষের আইনজীবী" },
  "Wage Calculator": { en: "Wage Calculator", bn: "মজুরির হিসাব" },
  "Citation Verifier": { en: "Citation Verifier", bn: "আইনি সূত্র যাচাই" },
  "Virtual Bench": { en: "Virtual Bench", bn: "ভার্চুয়াল বেঞ্চ" },
  Critic: { en: "Critic", bn: "পুনর্যাচাই" },
  "Memo Drafter": { en: "Memo Drafter", bn: "মেমো লেখা" },
};

export type LaneState = "waiting" | "working" | "done";

export interface Lane {
  id: LaneId;
  state: LaneState;
  /** the agent's latest line, as it sent it */
  message: string;
}

const laneOf = (agent: string | null): LaneId | null => {
  if (!agent) return null;
  const base = agent.split(" · ")[0];
  return base in LANE_LABEL ? (base as LaneId) : null;
};

/* ------------------------------------------------------------------ risks */

export type ClaimVerdict = "verified" | "partial" | "dropped";

export interface LiveClaim {
  claimId: string;
  citationId: string;
  verdict: ClaimVerdict;
  /** the first gate that failed, for a dropped claim */
  failedGate: string | null;
}

export interface LiveRisk {
  id: string;
  title: L10n;
  severity: Severity;
  origin: string;
  agent: string | null;
  claims: LiveClaim[];
  /** checking: no verdict yet · verified: at least one claim stands · dropped: verification ended and none stood */
  state: "checking" | "verified" | "dropped";
}

const CLAIM_EVENTS: Record<string, ClaimVerdict> = { claim_verified: "verified", claim_partial: "partial", claim_dropped: "dropped" };
const GATE_ORDER = ["existence", "fidelity", "entailment", "currency"] as const;

export const GATE_LABEL: Record<string, L10n> = {
  existence: { en: "existence", bn: "আইনটি আছে কি না" },
  fidelity: { en: "quote fidelity", bn: "উদ্ধৃতি হুবহু কি না" },
  entailment: { en: "entailment", bn: "আইন এটা বলে কি না" },
  currency: { en: "currency", bn: "আইন বহাল কি না" },
};

const failedGate = (gates: ClaimEventData["gates"]): string | null =>
  GATE_ORDER.find((g) => (gates[g] as GateStatus | undefined) === "fail") ?? null;

/* ------------------------------------------------------------------ the run */

export interface LiveRun {
  lanes: Record<LaneId, Lane>;
  risks: LiveRisk[];
  /** claims announced to the verifier, and those with a verdict so far */
  claimsTotal: number;
  claimsDone: number;
  /** seconds left on the verifier, from the recent pace; null until there is a pace to go on */
  etaSeconds: number | null;
  /** the take-home pay, as soon as the calculator has it */
  wage: { net: number; currency: string; pctDeducted: number; belowMinimum: boolean } | null;
  verifierDone: boolean;
}

/** the pace of the last few claim verdicts, in seconds per claim */
const RECENT = 6;

export function liveRun(events: TraceEvent[]): LiveRun {
  const lanes = Object.fromEntries(
    LANE_STAGES.flat().map((id) => [id, { id, state: "waiting", message: "" } as Lane]),
  ) as Record<LaneId, Lane>;
  const risks = new Map<string, LiveRisk>();
  const claimTimes: number[] = [];
  let claimsTotal = 0;
  let wage: LiveRun["wage"] = null;
  const seen = new Set<string>();

  for (const e of events) {
    const lane = laneOf(e.agent);
    if (lane) {
      const l = lanes[lane];
      if (e.type === "agent_done") l.state = "done";
      else if (l.state !== "done" || e.type === "agent_start") l.state = "working";
      // the agent's own lines only: model-call events carry a provider/model id, not something to read
      if (e.message && (e.type === "agent_start" || e.type === "agent_done" || e.type === "agent_progress")) l.message = e.message;
    }
    if (e.type === "agent_start" || e.type === "agent_progress") {
      if (lane === "Citation Verifier" && typeof e.data.claims === "number") claimsTotal += e.data.claims;
    }
    if (e.type === "agent_done" && lane === "Wage Calculator" && typeof e.data.net === "number") {
      wage = { net: e.data.net, currency: String(e.data.currency ?? ""), pctDeducted: Number(e.data.pct_deducted ?? 0), belowMinimum: !!e.data.below_minimum };
    }
    if (isLiveEvent(e, "risk_found")) {
      const d = e.data;
      risks.set(d.risk_id, {
        id: d.risk_id,
        title: { en: e.message, bn: d.title_bn || e.message },
        severity: d.severity,
        origin: d.origin,
        agent: e.agent,
        claims: [],
        state: "checking",
      });
    }
    const verdict = CLAIM_EVENTS[e.type];
    if (verdict) {
      const d = e.data as unknown as ClaimEventData;
      if (!seen.has(d.claim_id)) claimTimes.push(e.t); // the Critic re-checks a dropped claim under the same id
      seen.add(d.claim_id);
      const r = risks.get(d.risk_id);
      if (r) {
        const claim = { claimId: d.claim_id, citationId: d.citation_id, verdict, failedGate: verdict === "dropped" ? failedGate(d.gates) : null };
        const i = r.claims.findIndex((c) => c.claimId === d.claim_id);
        if (i >= 0) r.claims[i] = claim; // the Critic re-anchors a dropped claim under the same id
        else r.claims.push(claim);
      }
    }
  }
  // the bench sits inside verification: it works while the verifier does and has no events of its own at the end
  if (lanes["Virtual Bench"].state === "working" && lanes["Citation Verifier"].state === "done") lanes["Virtual Bench"].state = "done";

  const verifierDone = lanes["Citation Verifier"].state === "done";
  for (const r of risks.values()) {
    if (r.claims.some((c) => c.verdict !== "dropped")) r.state = "verified";
    else if (verifierDone && r.claims.length) r.state = "dropped";
  }

  const claimsDone = Math.min(claimTimes.length, claimsTotal || claimTimes.length);
  const recent = claimTimes.slice(-RECENT);
  const pace = recent.length >= 3 ? (recent[recent.length - 1] - recent[0]) / (recent.length - 1) : null;
  const left = Math.max(0, claimsTotal - claimsDone);
  const etaSeconds = verifierDone ? 0 : pace !== null && claimsTotal > 0 ? Math.round(left * pace) : null;

  return { lanes, risks: [...risks.values()], claimsTotal, claimsDone, etaSeconds, wage, verifierDone };
}

/** "about 3 min left" / "under a minute left"; null when there is no estimate yet */
export function etaText(seconds: number | null): L10n | null {
  if (seconds === null) return null;
  const bnDigits = (n: number) => String(n).replace(/\d/g, (d) => "০১২৩৪৫৬৭৮৯"[Number(d)]);
  if (seconds < 60) return { en: "under a minute left for the law checks", bn: "আইন যাচাইয়ে আর এক মিনিটের কম" };
  const m = Math.round(seconds / 60);
  return { en: `about ${m} min left for the law checks`, bn: `আইন যাচাইয়ে আর প্রায় ${bnDigits(m)} মিনিট` };
}
