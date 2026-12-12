"use client";

/* The Case Room (spec 34.7): Counsel's running screen, after docs/design/case-room/reference.png.
 *
 * The agents as one strip; the contract as the models saw it (placeholders as black bars, clauses lit by severity);
 * every legal claim with its four gates, the bench voting and what was held back; the counts and a "Latest" feed.
 * Everything is read from the SSE trace through lib/caseRoom.ts, so it is the same on a live run and a replay. */

import { useMemo, useSyncExternalStore, type ReactNode } from "react";
import type { Severity, TraceEvent } from "@/lib/api";
import {
  benchCard, cacheChip, claimRows, clauseMarks, clock, counts, GATE_HEAD, GATE_KEYS, heldBack, JUDGE_NAME, JUDGES, KIND_WORD,
  latest, pieces, queueChip, queueText, summaryLine, type CellState, type ClaimRow, type Counts,
} from "@/lib/caseRoom";
import { liveRun, type LaneState } from "@/lib/liveRun";
import { Icon } from "@/components/shared/Icons";
import { CouncilAvatar } from "./Council";
import { SEVERITY_LABEL } from "./format";
import { TracePanel } from "./Panels";
import styles from "./caseRoom.module.css";
import shell from "./counsel.module.css";

/* ------------------------------------------------------------------ the run's clock */

let tickNow = 0;
function subscribeTick(onChange: () => void) {
  tickNow = Date.now();
  const id = setInterval(() => {
    tickNow = Date.now();
    onChange();
  }, 1000);
  return () => clearInterval(id);
}

/** seconds since the run started, on the run's own clock: the latest event's `t`, running on from its arrival */
export function useRunClock(events: TraceEvent[], lastAt: number | null): number {
  const now = useSyncExternalStore(subscribeTick, () => tickNow, () => 0);
  const last = events.length ? events[events.length - 1].t : 0;
  if (!lastAt || !now || events.some((e) => e.type === "done" || e.type === "error")) return last;
  return last + Math.max(0, (now - lastAt) / 1000);
}

/* ------------------------------------------------------------------ header chips */

/** the file, the free-tier queue, "From cache" and the elapsed time, in Counsel's top bar while a run is going */
export function RunChips({ events, lastAt, name }: { events: TraceEvent[]; lastAt: number | null; name: string | null }) {
  const nowT = useRunClock(events, lastAt);
  const start = events.find((e) => e.type === "start");
  const file = (typeof start?.data.filename === "string" && start.data.filename) || name;
  const queue = queueChip(events, nowT);
  const cache = cacheChip(events);
  return (
    <div className={shell.runChips}>
      {file && (
        <span className={shell.docPill} title={file}>
          <Icon name="file" size={15} />
          <span className={shell.docName}>{file}</span>
        </span>
      )}
      {queue && (
        <span className={shell.runChip} data-tone="queue">
          <Icon name="activity" size={14} />
          {queueText(queue)}
        </span>
      )}
      {cache && (
        <span className={shell.runChip}>
          <Icon name="repeat" size={14} />
          From cache: {cache.cached} of {cache.total} answers
        </span>
      )}
      <span className={shell.runClock}>
        <span className={shell.hideSm}>Elapsed </span>
        <b>{clock(nowT)}</b>
      </span>
    </div>
  );
}

/* ------------------------------------------------------------------ the room */

const WIDE = "(min-width: 1200px)";
function useWide() {
  return useSyncExternalStore(
    (onChange) => {
      const mq = window.matchMedia(WIDE);
      mq.addEventListener("change", onChange);
      return () => mq.removeEventListener("change", onChange);
    },
    () => window.matchMedia(WIDE).matches,
    () => true,
  );
}

export function CaseRoom({ events, salaryCheck }: { events: TraceEvent[]; salaryCheck?: ReactNode }) {
  const wide = useWide();
  const rows = useMemo(() => claimRows(events), [events]);
  const c = useMemo(() => counts(events), [events]);
  const summary = useMemo(() => summaryLine(events), [events]);
  return (
    <main className={styles.room}>
      <h1 className={styles.srOnly}>Case Room: the analysis, live</h1>
      <p className={styles.srOnly} role="status">
        {summary}
      </p>
      <Strip events={events} counts={c} />
      {salaryCheck && <div className={styles.salary}>{salaryCheck}</div>}
      {wide ? (
        <section className={`${styles.card} ${styles.docCol}`} aria-labelledby="cr-doc" tabIndex={0}>
          <h2 id="cr-doc" className={styles.kicker}>
            The contract as the models saw it
          </h2>
          <Contract events={events} />
        </section>
      ) : (
        <details className={`${styles.card} ${styles.docFold}`}>
          <summary>
            <Icon name="chevronRight" size={16} className={styles.chev} />
            <span>
              The contract as the models saw it
              {c.clauses !== null && (
                <span className={styles.muted}>
                  {" "}
                  · {c.clauses} clauses{c.identifiers !== null ? `, ${c.identifiers} identifiers hidden` : ""}
                </span>
              )}
            </span>
          </summary>
          <Contract events={events} />
        </details>
      )}
      <div className={styles.centre}>
        <Claims rows={rows} risks={c.risks} />
        <Bench events={events} />
        <Held events={events} />
      </div>
      <div className={styles.side}>
        <CountGrid c={c} />
        <Latest events={events} />
      </div>
      <details className={`${styles.card} ${styles.raw}`}>
        <summary>
          <Icon name="chevronRight" size={16} className={styles.chev} />
          Raw event log
        </summary>
        <TracePanel events={events} cards={false} />
      </details>
    </main>
  );
}

/* ------------------------------------------------------------------ strip */

const STATE_WORD: Record<LaneState, string> = { waiting: "waiting", working: "working", done: "done" };

/** "4 law packs" and the law the router switched off ("Labour Act 2006 off"), from its own event data */
function routerCount(events: TraceEvent[]): string | null {
  const e = events.find((x) => x.type === "agent_done" && x.agent === "Jurisdiction Router");
  const n = Array.isArray(e?.data.packs) ? e.data.packs.length : null;
  return n === null ? null : `${n} law pack${n === 1 ? "" : "s"}`;
}

function routerOff(events: TraceEvent[]): string | null {
  const e = events.find((x) => x.type === "agent_done" && x.agent === "Jurisdiction Router");
  const off = (e?.data.excluded as { label?: string }[] | undefined) ?? [];
  return off.length ? `${off[0].label ?? "one law"}${off.length > 1 ? ` +${off.length - 1}` : ""}` : null;
}

function Node({ name, state, count, off }: { name: string; state: LaneState; count?: string | null; off?: string | null }) {
  return (
    <div className={styles.node} data-state={state}>
      <span className={styles.dot} aria-hidden="true">
        {state === "done" && <Icon name="check" size={12} />}
      </span>
      <span className={styles.nodeText}>
        <span className={styles.nodeName}>
          {name}
          <span className={styles.srOnly}>, {STATE_WORD[state]}</span>
        </span>
        {count && <span className={styles.nodeCount}>{count}</span>}
        {off && (
          <span className={styles.nodeCount}>
            <s>{off}</s> off
          </span>
        )}
      </span>
    </div>
  );
}

function Strip({ events, counts: c }: { events: TraceEvent[]; counts: Counts }) {
  const run = useMemo(() => liveRun(events), [events]);
  const by = (agent: string) => events.filter((e) => e.type === "risk_found" && e.agent === agent).length;
  const lane = run.lanes;
  const wage = lane["Wage Calculator"];
  const playbook = by("Risk Analyst");
  const adversary = by("Adversarial Counsel");
  return (
    <section className={`${styles.card} ${styles.strip}`} aria-labelledby="cr-strip">
      <div className={styles.stripHead}>
        <h2 id="cr-strip" className={styles.kicker}>
          The agents, live
        </h2>
        <p className={styles.stripNote}>Every step below is a real event from the server, not a timer.</p>
      </div>
      <div className={styles.stripScroll} role="region" aria-label="The agents, live" tabIndex={0}>
        <ol className={styles.stages}>
          <li>
            <Node name="Ingestion" state={lane.Ingestion.state} count={c.clauses !== null ? `${c.clauses} clauses` : null} />
          </li>
          <li>
            <Node name="PII Shield" state={lane["PII Shield"].state} count={c.identifiers !== null ? `${c.identifiers} identifiers hidden` : null} />
          </li>
          <li>
            <Node name="Router" state={lane["Jurisdiction Router"].state} count={routerCount(events)} off={routerOff(events)} />
          </li>
          <li className={styles.group}>
            <ul aria-label="Side by side">
              <li>
                <Node name="Risk Analyst" state={lane["Risk Analyst"].state} count={playbook ? `${playbook} playbook risks` : null} />
              </li>
              <li>
                <Node name="Adversary" state={lane["Adversarial Counsel"].state} count={lane["Adversarial Counsel"].state === "done" || adversary ? `${adversary} more risks` : null} />
              </li>
              <li>
                <Node
                  name="Wage Calc"
                  state={wage.state}
                  count={wage.state !== "done" ? null : run.wage ? `${run.wage.pctDeducted}% deducted` : "no salary terms"}
                />
              </li>
            </ul>
          </li>
          <li>
            <Node name="Verifier + Bench" state={lane["Citation Verifier"].state} count={c.claimsTotal ? `${c.claimsDone} of ${c.claimsTotal} claims checked` : null} />
          </li>
          <li>
            <Node name="Critic" state={lane.Critic.state} />
          </li>
          <li>
            <Node name="Memo Drafter" state={lane["Memo Drafter"].state} />
          </li>
        </ol>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ the contract */

function Contract({ events }: { events: TraceEvent[] }) {
  const marks = useMemo(() => clauseMarks(events), [events]);
  const doc = events.find((e) => e.type === "document");
  const clauses = (doc?.data.clauses as { id: string; text: string }[] | undefined) ?? [];
  return (
    <>
      {!doc ? (
        <p className={styles.muted}>The PII Shield is hiding the identifiers…</p>
      ) : (
        <ol className={styles.clauses}>
          {clauses.map((cl) => {
            const sev = marks[cl.id] as Severity | undefined;
            return (
              <li key={cl.id} className={styles.clause} data-sev={sev}>
                {pieces(cl.text).map((p, i) =>
                  "kind" in p ? (
                    <span key={i} className={styles.bar}>
                      <span className={styles.srOnly}>[hidden {KIND_WORD[p.kind] ?? "identifier"}]</span>
                    </span>
                  ) : (
                    <span key={i}>{p.text}</span>
                  ),
                )}
                {sev && <span className={styles.sevTag}> {SEVERITY_LABEL[sev]}</span>}
              </li>
            );
          })}
          {doc.data.truncated === true && <li className={styles.muted}>The rest of the contract is in the memo once the run ends.</li>}
        </ol>
      )}
      <p className={styles.docNote}>
        <Icon name="lock" size={16} />
        Hidden before any model call. Models see placeholders only.
      </p>
    </>
  );
}

/* ------------------------------------------------------------------ claims */

const CELL_ICON = { pass: "check", warn: "alert", fail: "x", skip: "minus" } as const;
const CELL_WORD: Record<CellState, string> = { pass: "passed", warn: "warning", fail: "failed", skip: "not run", pending: "not checked yet" };
const OUTCOME: Record<ClaimRow["state"], string> = { checking: "checking…", bench: "bench voting…", verified: "verified", partial: "partial", dropped: "held back" };

function Claims({ rows, risks }: { rows: ClaimRow[]; risks: number }) {
  return (
    <section className={`${styles.card} ${styles.claims}`} aria-labelledby="cr-claims">
      <h2 id="cr-claims" className={styles.title}>
        Every legal claim passes four gates
      </h2>
      <p className={styles.sub}>A claim that fails any gate is held back from the memo, but stays visible here.</p>
      {!rows.length ? (
        <p className={styles.muted}>
          {risks ? `${risks} risks found so far. Their legal claims join this table as the checks begin.` : "The legal claims join this table once the playbook has run."}
        </p>
      ) : (
        <table className={styles.gates}>
          <caption className={styles.srOnly}>Legal claims and the four gates each must pass</caption>
          <thead>
            <tr>
              <th scope="col">Claim</th>
              {GATE_KEYS.map((g) => (
                <th scope="col" key={g}>
                  <b>{GATE_HEAD[g].short}</b>
                  <span>{GATE_HEAD[g].what}</span>
                </th>
              ))}
              <th scope="col">
                <span className={styles.srOnly}>Outcome</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.claimId} data-state={r.state}>
                <th scope="row">{r.label}</th>
                {GATE_KEYS.map((g) => {
                  const cell = r.gates[g];
                  const voting = r.state === "bench" && g === "entailment";
                  return (
                    <td key={g} data-cell={voting ? "bench" : cell}>
                      <span className={styles.gShort} aria-hidden="true">
                        {GATE_HEAD[g].short}
                      </span>
                      {voting ? (
                        <>
                          <span className={styles.voting}>bench voting…</span>
                          <span className={`${styles.ring} ${styles.narrowOnly}`} aria-hidden="true" />
                        </>
                      ) : cell === "pending" ? (
                        <span className={styles.ring} aria-hidden="true" />
                      ) : (
                        <Icon name={CELL_ICON[cell]} size={16} />
                      )}
                      <span className={styles.srOnly}>
                        {GATE_HEAD[g].short} {GATE_HEAD[g].what}: {voting ? "the bench is voting" : CELL_WORD[cell]}
                      </span>
                    </td>
                  );
                })}
                <td className={styles.outcome} data-outcome={r.state}>
                  {r.state === "verified" && <Icon name="check" size={14} />}
                  {r.state === "bench" ? (
                    <>
                      <span className={styles.ring} aria-hidden="true" />
                      <span className={styles.narrowOnly}>{OUTCOME.bench}</span>
                    </>
                  ) : (
                    OUTCOME[r.state]
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/* ------------------------------------------------------------------ bench */

const VOTE = { supports: "supports", neutral: "neutral", contradicts: "disagrees" } as const;

function Bench({ events }: { events: TraceEvent[] }) {
  const card = useMemo(() => benchCard(events), [events]);
  if (!card) return null;
  return (
    <section className={styles.bench} aria-labelledby="cr-bench">
      <h2 id="cr-bench" className={styles.benchTitle}>
        Virtual Bench{card.label ? ` · ${card.label}` : ""}
      </h2>
      <p className={styles.benchSub}>{card.done ? "The ruling is in." : "A high-severity claim, so three judges vote on it."}</p>
      <ul className={styles.judges}>
        {JUDGES.map((p) => {
          const v = card.votes[p];
          return (
            <li key={p} className={styles.judge} data-persona={p}>
              <CouncilAvatar persona={p} size={40} />
              <span>
                <b>{JUDGE_NAME[p]}</b>
                <span className={styles.vote}>{v ? `${VOTE[v.verdict]} · ${SEVERITY_LABEL[v.severity]}` : card.done ? "no vote" : "thinking…"}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/* ------------------------------------------------------------------ held back */

function Held({ events }: { events: TraceEvent[] }) {
  const items = useMemo(() => heldBack(events), [events]);
  if (!items.length) return null;
  return (
    <section className={styles.held} aria-labelledby="cr-held">
      <h2 id="cr-held" className={styles.heldTitle}>
        <Icon name="x" size={16} /> Held back · {items.length}
      </h2>
      <ul className={styles.heldList}>
        {items.map((h, i) => (
          <li key={i}>
            <span className={styles.heldTag}>{h.kind === "gate" ? GATE_HEAD[h.gate].short : "Blocked"}</span>
            <span>
              <b>{h.label}</b>: {h.reason}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ------------------------------------------------------------------ counts and latest */

function CountGrid({ c }: { c: Counts }) {
  const n = (v: number | null) => (v === null ? "–" : v.toLocaleString("en-US"));
  const cells: [ReactNode, string][] = [
    [n(c.clauses), "clauses read"],
    [n(c.identifiers), "identifiers hidden"],
    [n(c.sections), "law sections searchable"],
    [n(c.risks), "risks found"],
    [
      <>
        {c.claimsDone}
        <small>/{c.claimsTotal}</small>
      </>,
      "claims checked",
    ],
    [n(c.invented), c.invented === 1 ? "invented citation caught" : "invented citations caught"],
  ];
  return (
    <section className={`${styles.card} ${styles.counts}`} aria-label="Counts">
      <dl className={styles.countGrid}>
        {cells.map(([v, label]) => (
          <div key={label} data-tone={label.startsWith("claims") ? "ok" : label.startsWith("invented") && c.invented ? "bad" : undefined}>
            <dt>{label}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Latest({ events }: { events: TraceEvent[] }) {
  const lines = useMemo(() => latest(events).slice(0, 12), [events]);
  return (
    <section className={`${styles.card} ${styles.latest}`} aria-labelledby="cr-latest">
      <h2 id="cr-latest" className={styles.kicker}>
        Latest
      </h2>
      {!lines.length ? (
        <p className={styles.muted}>Starting…</p>
      ) : (
        <ol className={styles.feed}>
          {lines.map((l, i) => (
            <li key={`${l.t}-${i}`}>
              <span className={styles.feedT}>{clock(l.t)}</span>
              <span>
                <b>{l.who}</b> · {l.what}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
