"use client";

import { useMemo, useState } from "react";
import { api, type Ablation, type AnalysisResult, type TraceEvent, type Verdict, type Verification } from "@/lib/api";
import { citeLabel, GATE_ICON, GATE_STATUS_LABEL, GATES, ORIGIN_LABEL, OUTCOME, VERDICT_ICON, VERDICT_LABEL, WRONG_WHY } from "./format";
import { memoCitations } from "@/lib/labels";
import { Icon } from "@/components/shared/Icons";
import { RatifyBadge } from "@/components/shared/RatifyBadge";
import styles from "./counsel.module.css";

/* ------------------------------------------------------------------ Ledger */

export function LedgerPanel({ result }: { result: AnalysisResult }) {
  const [filter, setFilter] = useState<Verdict | "all">("all");
  const count = (v: Verdict) => result.ledger.filter((x) => x.verdict === v).length;
  // spec 29 step 5.5: one collapsed group per risk; groups that lost a claim come first, the procedural facts last
  const groups = [
    ...result.risks.map((r) => ({ id: r.id, title: r.title.en, rows: result.ledger.filter((v) => v.claim.risk_id === r.id) })),
    { id: "P", title: "Procedural facts (what to do, where)", rows: result.ledger.filter((v) => v.claim.risk_id === "P") },
  ]
    .filter((g) => g.rows.length)
    .sort((a, b) => Number(b.rows.some((v) => v.verdict === "dropped")) - Number(a.rows.some((v) => v.verdict === "dropped")) || Number(a.id === "P") - Number(b.id === "P"));

  return (
    <div className={styles.panel}>
      <p className={styles.panelLead}>
        Every legal proposition the agents produced, and what the four checks decided. Rejected claims stay on this list but never
        reach the memo.
      </p>
      <div className={styles.panelBar}>
        <div className={styles.segmented} role="group" aria-label="Filter claims">
          {(["all", "verified", "partial", "dropped"] as const).map((f) => (
            <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}>
              {f === "all" ? "All" : VERDICT_LABEL[f]}
              <span className={styles.count}>{f === "all" ? result.ledger.length : count(f)}</span>
            </button>
          ))}
        </div>
        <dl className={styles.gateLegend}>
          {GATES.map((g) => (
            <div key={g.id}>
              <dt>{g.short}</dt>
              <dd>{g.name}</dd>
            </div>
          ))}
        </dl>
      </div>
      {groups.map((g) => {
        const shown = g.rows.filter((v) => filter === "all" || v.verdict === filter);
        if (!shown.length) return null;
        const dropped = g.rows.filter((v) => v.verdict === "dropped").length;
        return (
          <details key={g.id} className={styles.ledgerGroup} open={filter !== "all" || undefined}>
            <summary>
              <Icon name="chevronRight" size={16} className={styles.summaryChevron} />
              <span className={styles.ledgerGroupTitle}>{g.title}</span>
              <span className={styles.ledgerGroupCounts}>
                {g.rows.length - dropped} kept{dropped ? <b> · {dropped} dropped</b> : null}
              </span>
            </summary>
            <ol className={styles.ledger}>
              {shown.map((v) => (
      <li key={v.claim.id} className={styles.ledgerRow} data-verdict={v.verdict}>
        {/* spec 29 step 5.5: the whole top row is the link to the statute (a big target) */}
        {v.section?.url ? (
          <a href={v.section.url} target="_blank" rel="noreferrer" className={`${styles.ledgerTop} ${styles.ledgerLink}`}>
            <LedgerTop v={v} />
          </a>
        ) : (
          <div className={styles.ledgerTop}>
            <LedgerTop v={v} />
          </div>
        )}
        <p className={styles.prop}>
          {v.claim.proposition}
          <RatifyBadge r={result.ratification?.[v.claim.citation_id]} full />
        </p>
        <div className={styles.gates}>
          {GATES.map((g) => {
            const gate = v.gates.find((x) => x.gate === g.id);
            const st = gate?.status ?? "skip";
            return (
              <span
                key={g.id}
                className={styles.gate}
                data-status={st}
                title={`${g.name}: ${gate?.detail ?? GATE_STATUS_LABEL[st]}`}
                aria-label={`${g.name}: ${GATE_STATUS_LABEL[st]}`}
              >
                <Icon name={GATE_ICON[st]} size={12} />
                {g.short}
              </span>
            );
          })}
          <span className={styles.originTag}>from {ORIGIN_LABEL[v.claim.origin]}</span>
          {v.bench?.same_family && v.bench.same_family.length > 0 && (
            <span className={styles.chip} data-tone="warn" title={`${v.bench.same_family.join(" and ")} answered with models of one family after a fallback`}>
              same family (fallback)
            </span>
          )}
        </div>
        {v.gates
          .filter((g) => g.status === "fail" || g.status === "warn")
          .map((g) => (
            <p key={g.gate} className={styles.gateDetail} data-status={g.status}>
              {g.detail}
            </p>
          ))}
        {v.note && <p className={styles.gateDetail}>{v.note}</p>}
        {v.claim.quote && v.section && (
          <blockquote className={styles.quote} lang={v.section.lang}>
            “{v.claim.quote}”
          </blockquote>
        )}
      </li>
              ))}
            </ol>
          </details>
        );
      })}
    </div>
  );
}

function LedgerTop({ v }: { v: Verification }) {
  return (
    <>
      <span className={styles.claimId}>{v.claim.id}</span>
      {v.section ? <span className={styles.citeLink}>{citeLabel(v.section)}</span> : <code>{v.claim.citation_id}</code>}
      <span className={styles.verdictPill} data-verdict={v.verdict}>
        <Icon name={VERDICT_ICON[v.verdict]} size={13} />
        {VERDICT_LABEL[v.verdict]}
      </span>
      {v.section?.url && <Icon name="external" size={14} className={styles.extIcon} />}
    </>
  );
}

/* ------------------------------------------------------------------ Trace */

const AGENT_ORDER = ["Ingestion", "PII Shield", "Jurisdiction Router", "Risk Analyst", "Adversarial Counsel", "Wage Calculator", "Citation Verifier", "Virtual Bench", "Critic", "Memo Drafter"];

/** `cards={false}`: the log list only (the Case Room's "Raw event log", spec 34.7, where the strip shows the agents) */
export function TracePanel({ events, cards = true }: { events: TraceEvent[]; cards?: boolean }) {
  const [showCalls, setShowCalls] = useState(false);
  const calls = events.filter((e) => e.type === "llm_call");
  const shown = events.filter((e) => e.type !== "ping" && (showCalls || e.type !== "llm_call"));
  const agents = useMemo(() => {
    const seen = new Map<string, { start?: number; end?: number; msg?: string }>();
    for (const e of events) {
      if (!e.agent) continue;
      const base = AGENT_ORDER.find((a) => e.agent!.startsWith(a)) ?? e.agent;
      const cur = seen.get(base) ?? {};
      if (e.type === "agent_start" && cur.start === undefined) cur.start = e.t;
      if (e.type === "agent_done") {
        cur.end = e.t;
        cur.msg = e.message;
      }
      seen.set(base, cur);
    }
    return AGENT_ORDER.filter((a) => seen.has(a)).map((a) => ({ name: a, ...seen.get(a)! }));
  }, [events]);

  return (
    <div className={styles.panel}>
      {cards && <div className={styles.agentGrid}>
        {agents.map((a) => (
          <div key={a.name} className={styles.agentCell} data-state={a.end !== undefined ? "done" : "run"}>
            <b>
              <Icon name={a.end !== undefined ? "checkCircle" : "activity"} size={14} />
              {a.name}
            </b>
            <span>{a.end !== undefined ? a.msg : "working…"}</span>
          </div>
        ))}
      </div>}
      <label className={styles.toggle}>
        <input type="checkbox" checked={showCalls} onChange={(e) => setShowCalls(e.target.checked)} /> Include the {calls.length} individual model calls
      </label>
      {/* these two boxes scroll inside the page, so a keyboard must be able to reach them (spec 36) */}
      <ol className={styles.trace} tabIndex={0} aria-label="Agent log">
        {shown.map((e, i) => (
          <li key={i} className={styles.traceRow} data-type={e.type}>
            <span className={styles.traceT}>{e.t.toFixed(2)}s</span>
            <span className={styles.traceAgent}>{e.agent ?? "system"}</span>
            <span className={styles.traceMsg}>{e.type === "step" ? `step complete: ${e.message}` : e.message}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/* ------------------------------------------------------------------ Ablation */

export function AblationPanel({ result }: { result: AnalysisResult }) {
  const [data, setData] = useState<Ablation | null>(result.ablation);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setData(await api.ablation(result.job_id));
    } catch (e) {
      setError((e as Error).message.replace(/^\d+: /, ""));  // e.g. the guest limit says "try again later"
    } finally {
      setBusy(false);
    }
  };

  if (!data) {
    return (
      <div className={styles.panel}>
        <p className={styles.panelLead}>
          Ask a single language model, with one plain prompt, to find the risks and cite the law. Then run its citations through the
          same gates and compare.
        </p>
        <button type="button" className={styles.primaryBtn} onClick={run} disabled={busy}>
          <Icon name="activity" size={16} />
          {busy ? "Running the baseline…" : "Run plain-LLM baseline"}
        </button>
        {error && <p className={styles.errorBox}>{error}</p>}
      </div>
    );
  }
  const memo = memoCitations(result);
  const left = data.ain_citations - data.ain_verified;
  // only law Jukti can check counts; a comparison stored before spec 29 step 2.2 has no counts, so they come from its rows
  const tally = (tone: "ok" | "bad" | "none") => data.rows.filter((r) => OUTCOME[r.outcome].tone === tone).length;
  const checkable = tally("ok") + tally("bad");
  const wrong = tally("bad");
  const unchecked = tally("none");
  const plainPct = checkable ? Math.round((100 * tally("ok")) / checkable) : 0;
  return (
    <div className={styles.panel}>
      <div className={styles.versus}>
        <div className={styles.vsCol} data-side="plain">
          <span className={styles.vsLabel}>Plain LLM · one prompt</span>
          <span className={styles.vsBig}>{checkable ? `${plainPct}%` : "–"}</span>
          <span className={styles.vsSub}>
            {wrong} of {checkable} checkable {checkable === 1 ? "citation was" : "citations were"} wrong
            {unchecked > 0 && `; ${unchecked} could not be checked here`}
          </span>
          <span className={styles.judgeModel}>{data.plain_model}</span>
        </div>
        <div className={styles.vsCol} data-side="ain">
          <span className={styles.vsLabel}>Jukti · memo</span>
          {/* counted from the ledger, never typed in: a warning (the quote differs a little, an older translation) is named */}
          <span className={styles.vsBig}>{memo.pct === null ? "–" : `${memo.pct}%`}</span>
          <span className={styles.vsSub}>
            {memo.cited === 0
              ? "the memo cites no law: it found no risk that stands"
              : `of the memo's ${memo.cited} ${memo.cited === 1 ? "citation holds" : "citations hold"} up: ${memo.passed} passed every check${memo.warned ? `, ${memo.warned} passed with a warning` : ""}`}
            {data.ain_citations > 0 && (left ? `; ${left} of ${data.ain_citations} proposed claims left out` : `; none of ${data.ain_citations} proposed claims had to be left out`)}
          </span>
        </div>
      </div>
      <ol className={styles.ledger}>
        {data.rows.map((r, i) => {
          const o = OUTCOME[r.outcome];
          const verdict = o.tone === "ok" ? "verified" : o.tone === "bad" ? "dropped" : "unchecked";
          return (
            <li key={i} className={styles.ledgerRow} data-verdict={verdict}>
              <div className={styles.ledgerTop}>
                <span className={styles.claimId}>{r.risk}</span>
                <span className={styles.citeLink}>{r.cited}</span>
                <span className={styles.verdictPill} data-verdict={verdict}>
                  <Icon name={o.tone === "ok" ? "checkCircle" : o.tone === "bad" ? "xCircle" : "minus"} size={13} />
                  {o.label}
                  {r.why && `: ${WRONG_WHY[r.why]}`}
                </span>
              </div>
              <p className={styles.prop}>{r.claim}</p>
              <p className={styles.gateDetail}>{r.detail}</p>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/* ------------------------------------------------------------------ Privacy */

export function PrivacyPanel({ result }: { result: AnalysisResult }) {
  const p = result.privacy;
  const byModel = useMemo(() => {
    const m = new Map<string, { calls: number; chars: number; cached: number; fallback: number; recorded: number; why: Set<string> }>();
    for (const c of p.outbound_calls) {
      const key = `${c.provider} · ${c.model}`;
      const cur = m.get(key) ?? { calls: 0, chars: 0, cached: 0, fallback: 0, recorded: 0, why: new Set<string>() };
      cur.fallback += c.fallback ? 1 : 0;
      cur.recorded += c.recorded && !c.fallback ? 1 : 0;
      if (c.fallback && c.fallback_reason) cur.why.add(c.fallback_reason);
      cur.calls++;
      cur.chars += c.chars;
      cur.cached += c.cached ? 1 : 0;
      m.set(key, cur);
    }
    return [...m.entries()];
  }, [p.outbound_calls]);

  return (
    <div className={styles.panel}>
      <div className={styles.statRow}>
        <div>
          <span className={styles.statNum}>{p.redactions.length}</span>
          <span className={styles.statLabel}>identifiers redacted</span>
        </div>
        <div data-tone={p.image_left_device ? "warn" : "ok"}>
          <span className={styles.statNum}>{p.image_left_device ? "Yes" : "No"}</span>
          <span className={styles.statLabel}>photo sent to any server</span>
        </div>
        <div>
          <span className={styles.statNum}>{p.pii_leaks_blocked}</span>
          <span className={styles.statLabel}>outbound calls blocked by the PII guard</span>
        </div>
      </div>
      <div className={styles.kinds}>
        {Object.entries(p.counts).map(([k, n]) => (
          <span key={k} className={styles.chip}>
            {k} × {n}
          </span>
        ))}
      </div>
      <h4 className={styles.subhead}>Model calls (only redacted text is sent)</h4>
      <table className={styles.table}>
        <thead>
          <tr>
            <th>Provider · model</th>
            <th>Calls</th>
            <th>Chars sent</th>
            <th>From cache</th>
          </tr>
        </thead>
        <tbody>
          {byModel.map(([k, v]) => (
            <tr key={k}>
              <td>
                {k}
                {v.fallback > 0 && (
                  <span
                    className={styles.chip}
                    data-tone="warn"
                    style={{ marginLeft: 8 }}
                    title={`${v.fallback} of ${v.calls} calls: the configured model did not answer (${v.why.size ? [...v.why].join(", ") : "unavailable"}), so this model answered as the backup`}
                  >
                    {v.fallback === v.calls ? "fallback" : `${v.fallback} as fallback`}
                    {v.why.size === 1 && ` · ${[...v.why][0]}`}
                  </span>
                )}
                {v.recorded > 0 && (
                  <span
                    className={styles.chip}
                    style={{ marginLeft: 8 }}
                    title={`${v.recorded} of ${v.calls} calls replayed a recorded answer from this model; it is no longer called`}
                  >
                    {v.recorded === v.calls ? "recorded" : `${v.recorded} recorded`}
                  </span>
                )}
              </td>
              <td>{v.calls}</td>
              <td>{v.chars.toLocaleString()}</td>
              <td>{v.cached}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h4 className={styles.subhead}>Exactly what the models saw</h4>
      <pre className={styles.redacted} tabIndex={0} aria-label="The contract as the models saw it">
        {p.redacted_text}
      </pre>
    </div>
  );
}
