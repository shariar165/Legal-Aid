"use client";

import Link from "next/link";
import { useCallback, useMemo, useState, useSyncExternalStore, type FormEvent } from "react";
import { api, type AnalysisResult, type Risk, type Severity } from "@/lib/api";
import { useAnalysis, type OcrCheck } from "@/lib/useAnalysis";
import { useLawChanges } from "@/lib/useLawChanges";
import { LawChangeBanner } from "./LawChangeBanner";
import { AccountMenu, useMe } from "./Account";
import { ERRORS, errorDetail } from "@/lib/errors";
import { CouncilFaces, CouncilPanel, type CouncilNav, type CouncilTarget } from "./Council";
import { isNonObvious, money, SEVERITY_LABEL, SEVERITY_RANK } from "./format";
import { memoCitations, memoCitationsLine } from "@/lib/labels";
import { MemoTable } from "./MemoTable";
import { Icon, type IconName } from "@/components/shared/Icons";
import { AblationPanel, LedgerPanel, PrivacyPanel, TracePanel } from "./Panels";
import { RiskCard } from "./RiskCard";
import { CaseRoom, RunChips } from "./CaseRoom";
import { Tour } from "./Tour";
import { CaseDesk } from "./desk/CaseDesk";
import styles from "./counsel.module.css";
import { Logo } from "@/components/brand/Logo";
import { ThemeToggle } from "@/components/shared/ThemeToggle";

const noSubscribe = () => () => {};

/* Case Desk is the default; the Contract tab folded into its left pane (spec 20). The open tab lives in the address
   (#memo, #council, #checks), so a refresh or a link comes back to it (spec 36). */
type View = "desk" | "memo" | "council" | "checks";
const VIEWS: View[] = ["desk", "memo", "council", "checks"];
const VIEW_EVENT = "jukti-view";
const readView = (): View => VIEWS.find((v) => location.hash === `#${v}`) ?? "desk";

function subscribeView(onChange: () => void) {
  const events = [VIEW_EVENT, "hashchange", "popstate"];
  for (const e of events) window.addEventListener(e, onChange);
  return () => {
    for (const e of events) window.removeEventListener(e, onChange);
  };
}

function showView(v: View, search = location.search) {
  window.history.replaceState(null, "", `${location.pathname}${search}${v === "desk" ? "" : `#${v}`}`);
  window.dispatchEvent(new Event(VIEW_EVENT));
}

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];

/* spec 29 step 5.2: who found a risk, for the memo's filter. The wage calculator's risks sit with the playbook's rules. */
type OriginGroup = "playbook" | "adversary" | "policy";
const ORIGIN_GROUPS: OriginGroup[] = ["playbook", "adversary", "policy"];
const ORIGIN_GROUP_LABEL: Record<OriginGroup, string> = { playbook: "Playbook", adversary: "Adversary", policy: "Policy check" };
const originGroup = (r: Risk): OriginGroup => (r.origin === "adversary" ? "adversary" : r.origin === "policy" ? "policy" : "playbook");

/* live risks, most serious first */
function liveRisks(result: AnalysisResult) {
  return result.risks.filter((r) => r.status !== "dropped").sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity]);
}

export function CounselApp({ jobId }: { jobId: string }) {
  const analysis = useAnalysis(jobId);
  const me = useMe();
  const { result, status, events, error } = analysis;
  const law = useLawChanges(result ? result.job_id : null);
  const view = useSyncExternalStore(subscribeView, readView, () => "desk" as View);
  // spec 29 step 8.2: ?tour=1 walks a judge through the proof
  const tourOn = useSyncExternalStore(noSubscribe, () => new URLSearchParams(location.search).get("tour") === "1", () => false);
  const [tourClosed, setTourClosed] = useState(false);
  const [checkTab, setCheckTab] = useState<CheckTab>("ledger");
  const [deskClause, setDeskClause] = useState<string | null>(null);
  const [target, setTarget] = useState<CouncilTarget>("all");
  const [riskId, setRiskId] = useState<string | null>(null);
  const [focusRisk, setFocusRisk] = useState<string | null>(null);

  const go = useCallback((v: View, anchor?: string) => {
    showView(v);
    requestAnimationFrame(() => {
      const el = anchor ? document.getElementById(anchor) : null;
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      else window.scrollTo({ top: 0 });
    });
  }, []);

  const open = useCallback(
    (t: CouncilTarget, risk?: string | null) => {
      setTarget(t);
      if (risk !== undefined) setRiskId(risk);
      go("council");
    },
    [go],
  );
  const nav: CouncilNav = { target, riskId, setTarget, setRiskId, open };

  const showRisk = (id: string) => {
    setFocusRisk(id);
    go("memo", `risk-${id}`);
  };

  const live = useMemo(() => (result ? liveRisks(result) : []), [result]);

  /** the memo, whichever tab is open: once it is on the page and laid out */
  const printMemo = () => {
    if (view !== "memo") go("memo");
    requestAnimationFrame(() => requestAnimationFrame(() => window.print()));
  };

  return (
    <div className={styles.page}>
      <header className={styles.topbar}>
        <div className={styles.topRow}>
          <Link href="/counsel" className={styles.brand} aria-label="যুক্তি · Jukti Counsel, start a new analysis">
            <Logo size={36} className={styles.brandMark} />
            <span className={styles.brandText}>
              যুক্তি · Jukti <span>Counsel</span>
            </span>
          </Link>
          {result && (
            <>
              <span className={styles.docPill} title={result.document.name}>
                <Icon name="file" size={15} />
                <span className={styles.docName}>{result.document.name}</span>
                {result.llm_mode !== "live" && (
                  <span className={styles.chip} data-tone="warn" title="Answers come from saved or offline model responses">
                    {result.llm_mode === "fake" ? (
                      <>
                        {/* a phone keeps room for the file name with the short word */}
                        <span className={styles.hideSm}>Offline demo</span>
                        <span className={styles.showSm}>Demo</span>
                      </>
                    ) : (
                      "Replay"
                    )}
                  </span>
                )}
              </span>
              <div className={styles.actions}>
                <Link href="/counsel" className={`${styles.quietBtn} ${styles.newBtn}`} title="Analyse another contract" aria-label="New analysis">
                  <Icon name="plus" size={16} />
                  <span className={`${styles.hideSm} ${styles.newLabel}`}>New analysis</span>
                </Link>
                <button type="button" className={styles.iconBtn} onClick={printMemo} aria-label="Print memo" title="Print memo">
                  <Icon name="printer" size={18} />
                </button>
                {/* named at every width: a phone hides the text and shows only the icon */}
                <a className={styles.primaryBtn} href={api.memoUrl(result.job_id)} aria-label="Download memo">
                  <Icon name="download" size={16} />
                  <span>Download memo</span>
                </a>
                <ThemeToggle className={styles.themeBtn} />
                <AccountMenu />
              </div>
            </>
          )}
          {!result && status !== "error" && events.length > 0 && <RunChips events={events} lastAt={analysis.lastAt} name={analysis.name} />}
          {!result && (
            <div className={styles.actions}>
              <ThemeToggle className={styles.themeBtn} />
              <AccountMenu />
            </div>
          )}
        </div>
        {result && (
          <nav className={styles.views} aria-label="Sections">
            <ViewTab id="desk" view={view} icon="scale" onClick={() => go("desk")}>
              Case Desk
            </ViewTab>
            <ViewTab id="memo" view={view} icon="book" count={live.length} onClick={() => go("memo")}>
              Memo
            </ViewTab>
            <ViewTab id="council" view={view} onClick={() => go("council")}>
              <CouncilFaces size={18} /> Council
            </ViewTab>
            <ViewTab id="checks" view={view} icon="shieldCheck" count={`${result.stats.verified}/${result.stats.claims}`} onClick={() => go("checks")}>
              Checks
            </ViewTab>
          </nav>
        )}
      </header>

      {status === "error" && (
        <main className={styles.narrow}>
          <div className={styles.stateCard} role="alert">
            <span className={styles.stateIcon} data-tone="bad">
              <Icon name="alert" size={22} />
            </span>
            {/* the API answers 404 both for a deleted job and for someone else's, by design */}
            {error?.startsWith("404") ? (
              <>
                <h1 className={styles.stateTitle}>This analysis isn&apos;t available</h1>
                <p className={styles.stateText}>It may have been deleted, or it belongs to another account or device.</p>
                {me?.kind !== "account" && (
                  <p className={styles.stateText}>
                    Saved it in your account? <Link href={`/login?next=${encodeURIComponent(`/counsel/${jobId}`)}`}>Sign in</Link> to open it.
                  </p>
                )}
              </>
            ) : (
              (() => {
                // the message says what to do (spec 29 step 1.4); the raw text goes under Details
                const code = analysis.errorCode ?? (error === "offline" ? "offline" : "failed");
                const detail = errorDetail(error, code);
                return (
                  <>
                    <h1 className={styles.stateTitle}>{ERRORS[code].title.en}</h1>
                    <p className={styles.stateText}>{ERRORS[code].body.en}</p>
                    {detail && (
                      <details className={styles.errorDetails}>
                        <summary>Details</summary>
                        <p>{detail}</p>
                      </details>
                    )}
                  </>
                );
              })()
            )}
            <div className={styles.stateActions}>
              {analysis.errorCode === "offline" && (
                <button type="button" className={styles.primaryBtn} onClick={() => analysis.resume(jobId)}>
                  <Icon name="repeat" size={16} />
                  Try again
                </button>
              )}
              <Link href="/counsel" className={analysis.errorCode === "offline" ? styles.secondaryBtn : styles.primaryBtn}>
                <Icon name="arrowLeft" size={16} />
                Start a new analysis
              </Link>
            </div>
          </div>
        </main>
      )}

      {result && (
        <LawChangeBanner
          result={result}
          changes={law.changes}
          onReverified={async () => {
            await analysis.reload();
            await law.refresh();
          }}
        />
      )}

      {result?.unfinished?.map((n) => (
        <p key={n.en} className={styles.unfinishedNote} role="status">
          <Icon name="alert" size={16} />
          {n.en}
        </p>
      ))}

      {status !== "error" && !result && analysis.trouble && (
        <p className={styles.troubleNote} role="status">
          <Icon name="activity" size={16} />
          {events.length ? "The connection dropped. Reconnecting; the analysis itself goes on." : "Waiting for the server. If it was asleep, this can take up to a minute."}
        </p>
      )}

      {status !== "error" && !result && (
        <Progress
          events={events}
          ocrCheck={analysis.ocrCheck}
          confirmed={analysis.confirmed}
          onConfirm={analysis.confirm}
        />
      )}

      {result && view === "desk" && (
        <CaseDesk result={result} reload={analysis.reload} onAsk={(id) => open("all", id)} clause={deskClause} />
      )}
      {result && view === "memo" && (
        <Report
          result={result}
          live={live}
          focusRisk={focusRisk}
          onAsk={(id) => open("all", id)}
          onCouncil={() => open("all", null)}
          onChecks={() => {
            setCheckTab("ledger");
            go("checks");
          }}
          onCompare={() => {
            setCheckTab("ablation");
            go("checks");
          }}
          onJump={showRisk}
          onClause={(id) => {
            setDeskClause(id);
            go("desk");
          }}
        />
      )}
      {result && (
        <main className={styles.wide} hidden={view !== "council"}>
          <CouncilPanel result={result} nav={nav} />
        </main>
      )}
      {result && tourOn && !tourClosed && (
        <Tour
          result={result}
          onClose={() => {
            setTourClosed(true);
            showView(view, ""); // without ?tour=1 a refresh does not start the walk again
          }}
          onView={(v) => {
            if (v === "checks-ledger" || v === "checks-ablation") setCheckTab(v === "checks-ledger" ? "ledger" : "ablation");
            go(v === "checks-ledger" || v === "checks-ablation" ? "checks" : v);
          }}
        />
      )}
      {result && view === "checks" && <Checks key={checkTab} result={result} events={result.trace.length ? result.trace : events} initial={checkTab} />}
    </div>
  );
}

function ViewTab({
  id,
  view,
  icon,
  count,
  onClick,
  children,
}: {
  id: View;
  view: View;
  icon?: IconName;
  count?: number | string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button type="button" className={styles.viewTab} aria-current={view === id ? "page" : undefined} onClick={onClick}>
      {icon && <Icon name={icon} size={16} />}
      {children}
      {count !== undefined && <span className={styles.count}>{count}</span>}
    </button>
  );
}

/* ------------------------------------------------------------------ Running */

function Progress({
  events,
  ocrCheck,
  confirmed,
  onConfirm,
}: {
  events: AnalysisResult["trace"];
  ocrCheck: OcrCheck | null;
  confirmed: boolean;
  onConfirm: (value: string) => Promise<void>;
}) {
  const needsCheck = !!ocrCheck && !confirmed;
  // spec 34.7: the Case Room replaces spec 29's lanes, live risk cards and agent log; the salary check stays first
  return (
    <CaseRoom
      events={events}
      salaryCheck={
        needsCheck ? (
          <div className={styles.stateCard}>
            <p className={styles.kicker}>One figure needs you</p>
            <p className={styles.stateText}>One figure in the photo is hard to read. Please confirm it below; the rest of the review carries on meanwhile.</p>
            <SalaryCheck check={ocrCheck} onConfirm={onConfirm} />
          </div>
        ) : undefined
      }
    />
  );
}

/* The photo's salary was read with low confidence: a human confirms or corrects it before the wage maths runs. */
function SalaryCheck({ check, onConfirm }: { check: OcrCheck; onConfirm: (value: string) => Promise<void> }) {
  const [value, setValue] = useState(check.value);
  const [editing, setEditing] = useState(false);
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!value.trim()) return;
    setSending(true);
    setErr(null);
    try {
      await onConfirm(value.trim());
    } catch (x) {
      setErr((x as Error).message.replace(/^\d+: /, ""));
      setSending(false);
    }
  };
  return (
    <form className={styles.salaryCheck} onSubmit={submit} aria-labelledby="salary-check-title">
      <span className={styles.salaryIcon} aria-hidden="true">
        <Icon name="camera" size={18} />
      </span>
      <div className={styles.salaryBody}>
        <p id="salary-check-title" className={styles.salaryTitle}>
          Check the monthly salary
          <span className={styles.chip} data-tone="warn">
            Read with {Math.round(check.confidence * 100)}% confidence
          </span>
        </p>
        <p className={styles.salaryText}>The wage calculation uses this number, so it must match the contract.</p>
        {editing ? (
          <div className={styles.salaryRow}>
            <label className={styles.salaryInput}>
              <span>{check.currency}</span>
              <input value={value} inputMode="numeric" autoFocus onChange={(e) => setValue(e.target.value)} aria-label="Monthly salary" />
            </label>
            <button type="submit" className={styles.primaryBtn} disabled={sending}>
              {sending ? "Saving…" : "Save"}
            </button>
          </div>
        ) : (
          <div className={styles.salaryRow}>
            <span className={styles.salaryValue}>
              {check.currency} {value}
            </span>
            <button type="submit" className={styles.primaryBtn} disabled={sending}>
              <Icon name="check" size={16} />
              {sending ? "Confirming…" : "Yes, this is correct"}
            </button>
            <button type="button" className={styles.secondaryBtn} disabled={sending} onClick={() => setEditing(true)}>
              Correct it
            </button>
          </div>
        )}
        {err && (
          <p className={styles.errorBox} role="alert">
            <Icon name="alert" size={16} />
            {err}
          </p>
        )}
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------ Report */

interface ReportProps {
  result: AnalysisResult;
  live: Risk[];
  focusRisk: string | null;
  onAsk: (riskId: string) => void;
  onCouncil: () => void;
  onChecks: () => void;
  /** Checks › Compare: the plain chatbot's citations through the same gates (spec 29 step 5.4) */
  onCompare: () => void;
  onJump: (riskId: string) => void;
  onClause: (clauseId: string) => void;
}

function Report({ result, live, focusRisk, onAsk, onCouncil, onChecks, onCompare, onJump, onClause }: ReportProps) {
  const [sevFilter, setSevFilter] = useState<Severity | "all" | "nonobvious">("all");
  const [originFilter, setOriginFilter] = useState<OriginGroup | "all">("all");
  const [allFolded, setAllFolded] = useState(false);
  const withdrawn = result.risks.length - live.length;
  const counts = SEVERITIES.map((s) => [s, live.filter((r) => r.severity === s).length] as const).filter(([, n]) => n);
  const origins = ORIGIN_GROUPS.filter((g) => live.some((r) => originGroup(r) === g));
  const nonObvious = live.filter(isNonObvious).length;
  const shown = live.filter(
    (r) =>
      (sevFilter === "all" || (sevFilter === "nonobvious" ? isNonObvious(r) : r.severity === sevFilter)) &&
      (originFilter === "all" || originGroup(r) === originFilter),
  );
  const number = (r: Risk) => live.indexOf(r) + 1;
  const w = result.wage;
  const s = result.stats;
  const scale = w ? Math.max(w.promised, w.minimum_wage ?? 0) : 1;
  const pct = (n: number) => `${Math.max(0, Math.min(100, (100 * n) / scale))}%`;

  return (
    <main className={styles.reportGrid}>
      <div className={styles.reportMain}>
        <section className={styles.card} aria-labelledby="memo-title">
          <p className={styles.kicker}>Legal risk memo · Prepared for {result.memo.prepared_for}</p>
          <h1 id="memo-title" className={styles.memoTitle}>
            {live.length === 0 ? "No risks found" : `${live.length} ${live.length === 1 ? "risk needs" : "risks need"} your attention`}
          </h1>
          {result.ablation && (
            <button type="button" className={styles.linkBtn} onClick={onCompare}>
              Plain chatbot: {result.ablation.supported} of {result.ablation.checkable} checkable citations right · Jukti memo:{" "}
              {memoCitationsLine(memoCitations(result))}
            </button>
          )}
          {counts.length > 0 && (
            <div className={styles.sevCounts}>
              {counts.map(([sv, n]) => (
                <span key={sv} className={styles.sev} data-sev={sv}>
                  <span className={styles.sevDot} data-sev={sv} />
                  {n} {SEVERITY_LABEL[sv]}
                </span>
              ))}
            </div>
          )}
          {result.destination && (
            <p className={styles.destLine}>
              <span className={styles.chip} data-tone={result.destination.supported ? undefined : "warn"}>
                <Icon name="globe" size={13} />
                {result.destination.name.en}
              </span>
              <span>
                {result.destination.supported
                  ? `Host-country law checked: ${result.destination.law}.`
                  : `No ${result.destination.name.en} labour law in the corpus yet; only Bangladesh law and ILO standards were applied.`}
                {result.destination.help && ` Help on the ground: ${result.destination.help.en}.`}
              </span>
            </p>
          )}
          {result.route.scope_note && (
            <p className={styles.destLine}>
              <span className={styles.chip} data-tone="warn">
                <Icon name="globe" size={13} />
                Outside Jukti&apos;s focus
              </span>
              <span>{result.route.scope_note.en}</span>
            </p>
          )}
          <p className={styles.summary}>{result.memo.executive_summary}</p>
          <div className={styles.summaryBn}>
            <span className={styles.insetLabel}>বাংলা সারাংশ · Summary in Bangla</span>
            <p lang="bn">{result.memo.summary_bn}</p>
          </div>
          <details className={styles.laws}>
            <summary>
              <Icon name="chevronRight" size={16} className={styles.summaryChevron} />
              <span>
                <b>Laws applied:</b> {result.route.packs.length} sets of law · {result.route.excluded.length} not applied
              </span>
            </summary>
            <ul className={styles.packs}>
              {result.route.packs.map((p) => (
                <li key={p.pack} title={p.reason}>
                  <Icon name="check" size={14} />
                  <span>
                    <b>{p.label}</b>
                    <span>{p.reason}</span>
                  </span>
                </li>
              ))}
              {result.route.excluded.map((p) => (
                <li key={p.pack} data-off title={p.reason}>
                  <Icon name="minus" size={14} />
                  <span>
                    <b>{p.label}</b>
                    <span>Not applied: {p.reason}</span>
                  </span>
                </li>
              ))}
            </ul>
          </details>
        </section>

        {live.length > 0 && (
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Risks, most serious first</h2>
            <span className={styles.sectionMeta}>
              {live.length} {live.length === 1 ? "risk" : "risks"} · {nonObvious} non-obvious
            </span>
          </div>
        )}
        <MemoTable result={result} risks={shown} number={number} onJump={onJump} />

        {w && (
          <section className={styles.card} aria-labelledby="wage-title">
            <div className={styles.sectionHead}>
              <h2 id="wage-title" className={styles.cardTitle}>
                What the worker actually takes home
              </h2>
              <span className={styles.sectionMeta}>Plain arithmetic, no AI</span>
            </div>
            <div className={styles.kpis}>
              <div>
                <span className={styles.kpiLabel}>Promised</span>
                <span className={styles.kpiNum}>{money(w.currency, w.promised)}</span>
              </div>
              <div data-tone={w.over_cap ? "bad" : undefined}>
                <span className={styles.kpiLabel}>Deducted monthly</span>
                <span className={styles.kpiNum}>
                  − {money(w.currency, w.monthly_deductions)} <small>{w.pct_deducted}%</small>
                </span>
              </div>
              <div data-tone={w.below_minimum || w.over_cap ? "bad" : "ok"}>
                <span className={styles.kpiLabel}>Take-home</span>
                <span className={styles.kpiNum}>{money(w.currency, w.net)}</span>
              </div>
              {w.minimum_wage && (
                <div>
                  <span className={styles.kpiLabel}>Legal minimum</span>
                  <span className={styles.kpiNum}>{money(w.currency, w.minimum_wage)}</span>
                </div>
              )}
            </div>
            <div className={styles.wageBar} aria-hidden="true">
              <span className={styles.wageFill} data-bad={w.below_minimum || w.over_cap} style={{ width: pct(w.net) }} />
              {w.minimum_wage && <span className={styles.wageMin} style={{ left: pct(w.minimum_wage) }} />}
            </div>
            <div className={styles.wageLegend} aria-hidden="true">
              <span>
                <i data-k="net" data-bad={w.below_minimum || w.over_cap} /> Take-home
              </span>
              {w.minimum_wage && (
                <span>
                  <i data-k="min" /> Legal minimum
                </span>
              )}
            </div>
            <p className={styles.note}>{w.confirmed_by_user ? "Salary confirmed by the user after reading the photo." : "Salary as written in the document."}</p>
          </section>
        )}

        {/* spec 34.6: the filters are one segmented group; "Collapse all" stands apart as a text button */}
        {live.length > 1 && (
          <div className={styles.memoFilters}>
            {(counts.length > 1 || (nonObvious > 0 && nonObvious < live.length)) && (
              <div className={styles.segmented} role="group" aria-label="Filter risks">
                <button type="button" aria-pressed={sevFilter === "all"} onClick={() => setSevFilter("all")}>
                  All <span className={styles.count}>{live.length}</span>
                </button>
                {counts.length > 1 &&
                  counts.map(([sv, n]) => (
                    <button key={sv} type="button" aria-pressed={sevFilter === sv} onClick={() => setSevFilter(sv)}>
                      <span className={styles.sevDot} data-sev={sv} />
                      {SEVERITY_LABEL[sv]} <span className={styles.count}>{n}</span>
                    </button>
                  ))}
                {nonObvious > 0 && nonObvious < live.length && (
                  <button type="button" aria-pressed={sevFilter === "nonobvious"} onClick={() => setSevFilter("nonobvious")}>
                    <Icon name="sparkle" size={14} />
                    Non-obvious <span className={styles.count}>{nonObvious}</span>
                  </button>
                )}
              </div>
            )}
            {origins.length > 1 && (
              <div className={styles.segmented} role="group" aria-label="Filter risks by who found them">
                <button type="button" aria-pressed={originFilter === "all"} onClick={() => setOriginFilter("all")}>
                  Any source
                </button>
                {origins.map((g) => (
                  <button key={g} type="button" aria-pressed={originFilter === g} onClick={() => setOriginFilter(g)}>
                    {ORIGIN_GROUP_LABEL[g]} <span className={styles.count}>{live.filter((r) => originGroup(r) === g).length}</span>
                  </button>
                ))}
              </div>
            )}
            <button type="button" className={styles.collapseAll} aria-pressed={allFolded} onClick={() => setAllFolded((v) => !v)}>
              <Icon name="list" size={14} />
              {allFolded ? "Open the first three" : "Collapse all"}
            </button>
          </div>
        )}
        {shown.map((r, i) => (
          <RiskCard
            key={r.id}
            compact={allFolded || i >= 3}
            index={live.indexOf(r) + 1}
            risk={r}
            issue={result.memo.issues.find((x) => x.risk_id === r.id)}
            rows={result.ledger.filter((v) => v.claim.risk_id === r.id)}
            clauses={result.document.clauses.filter((c) => r.clause_ids.includes(c.id))}
            ratification={result.ratification}
            active={focusRisk === r.id}
            onAskCouncil={() => onAsk(r.id)}
            onClause={onClause}
          />
        ))}

        {withdrawn > 0 && (
          <p className={styles.notice}>
            <Icon name="info" size={16} />
            <span>
              {withdrawn} more possible {withdrawn === 1 ? "risk was" : "risks were"} left out because the law behind {withdrawn === 1 ? "it" : "them"} could
              not be verified.{" "}
              <button type="button" className={styles.linkBtn} onClick={onChecks}>
                See how we checked <Icon name="arrowRight" size={14} />
              </button>
            </span>
          </p>
        )}

        <details className={styles.more}>
          <summary>
            <Icon name="chevronRight" size={16} className={styles.summaryChevron} />
            Limits of this memo
          </summary>
          <ul className={styles.caveatList}>
            {result.memo.caveats.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </details>
      </div>

      {/* ---------------- at a glance */}
      <aside className={styles.aside} aria-label="At a glance">
        <section className={styles.asideCard}>
          <h2 className={styles.asideTitle}>At a glance</h2>
          {live.length > 0 && (
            <>
              <div className={styles.sevBar} aria-hidden="true">
                {counts.map(([sv, n]) => (
                  <span key={sv} data-sev={sv} style={{ flexGrow: n }} />
                ))}
              </div>
              <ul className={styles.sevLegend}>
                {counts.map(([sv, n]) => (
                  <li key={sv}>
                    <span className={styles.sevDot} data-sev={sv} />
                    {SEVERITY_LABEL[sv]}
                    <b>{n}</b>
                  </li>
                ))}
              </ul>
            </>
          )}
          <button type="button" className={styles.verifiedStat} onClick={onChecks}>
            <Icon name="shieldCheck" size={20} />
            <span>
              <b>
                {s.verified} of {s.claims}
              </b>{" "}
              legal claims passed every check
            </span>
            <Icon name="chevronRight" size={16} />
          </button>
        </section>

        {live.length > 0 && (
          <nav className={styles.asideCard} aria-label="Jump to a risk">
            <h2 className={styles.asideTitle}>Risks</h2>
            <ol className={styles.jumpList}>
              {live.map((r, i) => (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => {
                      if (!shown.includes(r)) {
                        setSevFilter("all");
                        setOriginFilter("all");
                      }
                      onJump(r.id);
                    }}
                  >
                    <span className={styles.jumpNum} data-sev={r.severity}>
                      {i + 1}
                    </span>
                    <span>{r.title.en}</span>
                  </button>
                </li>
              ))}
            </ol>
          </nav>
        )}


        <button type="button" className={styles.councilCta} onClick={onCouncil}>
          <CouncilFaces size={28} />
          <span className={styles.ctaText}>
            <b>Ask the council</b>
            <span>Three AI reviewers, grounded in verified law</span>
          </span>
          <Icon name="arrowRight" size={16} />
        </button>
      </aside>
    </main>
  );
}

/* ------------------------------------------------------------------ Verification */

type CheckTab = "ledger" | "trace" | "ablation" | "privacy";
const CHECK_TABS: { id: CheckTab; label: string; icon: IconName }[] = [
  { id: "ledger", label: "Citations", icon: "list" },
  { id: "trace", label: "Agent activity", icon: "activity" },
  { id: "ablation", label: "Compare with a plain chatbot", icon: "scale" },
  { id: "privacy", label: "Privacy", icon: "lock" },
];

function Checks({ result, events, initial = "ledger" }: { result: AnalysisResult; events: AnalysisResult["trace"]; initial?: CheckTab }) {
  const [tab, setTab] = useState<CheckTab>(initial);
  const s = result.stats;
  return (
    <main className={styles.wide}>
      <header className={styles.viewHead}>
        <h1 className={styles.viewTitle}>How we checked this memo</h1>
        <p className={styles.viewLead}>
          AI agents proposed legal points, and each one had to pass four checks before it could appear in the memo: the section must exist and apply to
          this contract, the quote must match the statute, independent AI judges must agree the law says what we claim, and the law must still be in
          force.
        </p>
      </header>
      <div className={styles.statRow}>
        <div>
          <span className={styles.statNum}>{s.claims}</span>
          <span className={styles.statLabel}>legal claims checked</span>
        </div>
        <div data-tone="ok">
          <span className={styles.statNum}>{s.verified}</span>
          <span className={styles.statLabel}>passed every check</span>
        </div>
        <div data-tone="warn">
          <span className={styles.statNum}>{s.partial}</span>
          <span className={styles.statLabel}>passed with a warning</span>
        </div>
        <div data-tone="bad">
          <span className={styles.statNum}>{s.dropped}</span>
          <span className={styles.statLabel}>rejected and left out</span>
        </div>
        <div>
          <span className={styles.statNum}>{s.seconds}s</span>
          <span className={styles.statLabel}>{s.llm_calls} AI model calls</span>
        </div>
      </div>
      <div className={styles.subTabs} role="tablist" aria-label="Verification details">
        {CHECK_TABS.map((t) => (
          <button
            key={t.id}
            id={`check-tab-${t.id}`}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            aria-controls="check-panel"
            className={styles.subTab}
            onClick={() => setTab(t.id)}
          >
            <Icon name={t.icon} size={15} />
            {t.label}
          </button>
        ))}
      </div>
      <div id="check-panel" role="tabpanel" aria-labelledby={`check-tab-${tab}`} className={styles.card}>
        {tab === "ledger" && <LedgerPanel result={result} />}
        {tab === "trace" && <TracePanel events={events} />}
        {tab === "ablation" && <AblationPanel result={result} />}
        {tab === "privacy" && <PrivacyPanel result={result} />}
      </div>
    </main>
  );
}
