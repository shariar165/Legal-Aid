"use client";

/* Counsel while a run is live (spec 29 step 4.3): one lane per agent, lit from the SSE stream, and a card for each
 * risk as soon as an agent finds it. A card says "Checking the law…" until its claims come back from the 4 gates,
 * then shows each citation: ✓ when it stands, ✕ in red with the gate that dropped it. */

import { useMemo } from "react";
import type { TraceEvent } from "@/lib/api";
import { etaText, GATE_LABEL, LANE_LABEL, LANE_STAGES, liveRun, type Lane, type LiveRisk } from "@/lib/liveRun";
import { Icon } from "@/components/shared/Icons";
import { SEVERITY_LABEL, SEVERITY_RANK } from "./format";
import styles from "./live.module.css";

export function LiveLanes({ events }: { events: TraceEvent[] }) {
  const run = useMemo(() => liveRun(events), [events]);
  return (
    <ol className={styles.lanes} aria-label="Agents">
      {LANE_STAGES.map((stage) => (
        <li key={stage.join("+")} className={styles.stage} data-parallel={stage.length > 1 || undefined}>
          {stage.map((id) => (
            <LaneRow key={id} lane={run.lanes[id]} />
          ))}
        </li>
      ))}
    </ol>
  );
}

const LANE_STATE = { waiting: "waiting", working: "working", done: "done" } as const;

function LaneRow({ lane }: { lane: Lane }) {
  return (
    <div className={styles.lane} data-state={lane.state}>
      <span className={styles.laneDot} aria-hidden="true">
        {lane.state === "done" ? <Icon name="check" size={12} /> : null}
      </span>
      <span className={styles.laneName}>{LANE_LABEL[lane.id].en}</span>
      <span className={styles.laneMsg}>
        <span className={styles.srOnly}>{LANE_STATE[lane.state]}: </span>
        {lane.state === "waiting" ? "Waiting" : lane.message || "At work"}
      </span>
    </div>
  );
}

/** the ETA line: from the claims left and the pace of the last verdicts */
export function useLiveRun(events: TraceEvent[]) {
  return useMemo(() => liveRun(events), [events]);
}

export function LiveEta({ events }: { events: TraceEvent[] }) {
  const run = useLiveRun(events);
  const eta = etaText(run.etaSeconds);
  if (run.claimsTotal === 0) return <>Live runs on free models take a few minutes. You can keep this tab open.</>;
  return (
    <>
      {run.claimsDone} of {run.claimsTotal} legal claims checked
      {eta ? ` · ${eta.en}` : " · estimating the time left…"}
    </>
  );
}

export function LiveRisks({ events }: { events: TraceEvent[] }) {
  const run = useLiveRun(events);
  const risks = [...run.risks].sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity]);
  if (!risks.length) return null;
  const standing = risks.filter((r) => r.state === "verified").length;
  return (
    <section className={styles.risks} aria-labelledby="live-risks-title">
      <h2 id="live-risks-title" className={styles.risksTitle}>
        Risks found so far
      </h2>
      <p className={styles.risksCount} aria-live="polite">
        {risks.length} found · {standing} backed by verified law
        {run.verifierDone ? "" : " · checking the rest"}
      </p>
      <ul className={styles.cards}>
        {risks.map((r) => (
          <LiveCard key={r.id} risk={r} />
        ))}
      </ul>
    </section>
  );
}

const ORIGIN: Record<string, string> = { playbook: "Playbook", adversary: "Adversary", calculator: "Wage calculator", policy: "Policy check" };

function LiveCard({ risk }: { risk: LiveRisk }) {
  return (
    <li className={styles.card} data-sev={risk.severity} data-state={risk.state}>
      <div className={styles.cardHead}>
        <span className={styles.sev}>{SEVERITY_LABEL[risk.severity]}</span>
        <span className={styles.origin}>{ORIGIN[risk.origin] ?? "Playbook"}</span>
      </div>
      <p className={styles.cardTitle}>{risk.title.en}</p>
      <p className={styles.cardState}>
        {risk.state === "checking" && (
          <>
            <Icon name="activity" size={16} /> Checking the law…
          </>
        )}
        {risk.state === "verified" && (
          <>
            <Icon name="checkCircle" size={16} /> Backed by verified law
          </>
        )}
        {risk.state === "dropped" && (
          <>
            <Icon name="xCircle" size={16} /> Dropped: no citation passed the 4 gates
          </>
        )}
      </p>
      {risk.claims.length > 0 && (
        <ul className={styles.claims} aria-label="Citations">
          {risk.claims.map((c) => (
            <li key={c.claimId} className={styles.claim} data-verdict={c.verdict}>
              {c.verdict === "dropped" ? <Icon name="x" size={14} /> : <Icon name="check" size={14} />}
              <span className={styles.cite}>{c.citationId}</span>
              <span className={styles.claimWhy}>
                {c.verdict === "dropped"
                  ? `dropped at ${c.failedGate ? GATE_LABEL[c.failedGate].en : "the gates"}`
                  : c.verdict === "partial"
                    ? "partly supported"
                    : "verified"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
