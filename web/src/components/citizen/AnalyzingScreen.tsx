"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { agentBn, isLiveEvent, type TraceEvent } from "@/lib/api";
import { STEPS } from "@/lib/citizen/analysis";
import { etaText, LANE_LABEL, liveRun, type LaneId } from "@/lib/liveRun";
import { formatNumber, STRINGS, type L10n, type Lang } from "@/lib/citizen/i18n";
import type { useAnalysis } from "@/lib/useAnalysis";
import { ApiError, serverAway } from "@/lib/api";
import { ERROR_UI, ERRORS, errorDetail, type ErrorAction, type ErrorCode } from "@/lib/errors";
import { amountChars, parseAmount } from "@/lib/labels";
import { amount as money } from "@/lib/money";
import { Icon } from "@/components/shared/Icons";
import { useScreenFocus } from "./useScreenFocus";
import styles from "./citizen.module.css";

const T = STRINGS.analyzing;

/** how long "Opening the result…" shows before the result opens by itself (spec 29 step 4.4) */
const AUTO_OPEN_MS = 1500;

/** one line of the live ticker in the screen's language: the agent's fixed name, never the model's words in Bangla */
function tickerLine(e: TraceEvent, lang: Lang): { agent: string; text: string } {
  const base = (e.agent ?? "").split(" · ")[0];
  const agent = lang === "bn" ? (agentBn(e) ?? LANE_LABEL[base as LaneId]?.bn ?? T.liveLabel.bn) : base;
  if (isLiveEvent(e, "risk_found")) return { agent, text: `${T.riskFound[lang]}: ${lang === "bn" ? e.data.title_bn || e.message : e.message}` };
  if (lang === "en") return { agent, text: e.message };
  return { agent, text: e.type === "agent_done" ? T.agentDone.bn : T.agentWorking.bn };
}

/** trying the same paper again can work for these; for the others "Try again" means another photo or file */
const SAME_AGAIN: ErrorCode[] = ["offline", "busy", "failed", "ocr_failed"];

interface Props {
  lang: Lang;
  analysis: ReturnType<typeof useAnalysis>;
  /** a sample's own title, shown instead of its file name */
  sampleTitle?: L10n | null;
  onResult: () => void;
  /** leave this run: the screen before it */
  onBack: () => void;
  /** run the same photo, file or sample once more */
  onAgain: () => void;
  /** a new photo taken from the error screen starts a new run (spec 29 step 1.4) */
  onPhoto: (file: File) => void;
  /** back to the samples on the home screen */
  onSample: () => void;
}

export function AnalyzingScreen({ lang, analysis, sampleTitle, onResult, onBack, onAgain, onPhoto, onSample }: Props) {
  const { stepsDone, ocrCheck, events, status, name, error, deviceOcr, trouble, confirmed } = analysis;
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [salaryError, setSalaryError] = useState<L10n | null>(null);
  const heading = useScreenFocus<HTMLHeadingElement>();
  const photoInput = useRef<HTMLInputElement>(null);

  /** Index of the step currently running; STEPS.length when all are done. */
  const current = STEPS.findIndex((s) => !stepsDone.includes(s.id));
  const done = status === "done";
  const stepIndex = current === -1 ? STEPS.length : current;
  // while the photo is read on the device, the bar fills the first step with that progress (spec 28)
  const pct = Math.round(((stepIndex + (done ? 0 : deviceOcr !== null ? deviceOcr * 0.9 : 0.5)) / STEPS.length) * 100);
  const shown = value ?? ocrCheck?.value ?? "";
  const canContinue = done && (!ocrCheck || confirmed);
  const run = useMemo(() => liveRun(events), [events]);
  const eta = etaText(run.etaSeconds);

  // the result opens by itself once it is ready, unless the salary still waits for the worker: one tap fewer
  const opening = canContinue;
  const openResult = useRef(onResult); // the parent passes a new function on each render: the timer must not restart
  useEffect(() => {
    openResult.current = onResult;
  }, [onResult]);
  useEffect(() => {
    if (!canContinue) return;
    const t = setTimeout(() => openResult.current(), AUTO_OPEN_MS);
    return () => clearTimeout(t);
  }, [canContinue]);

  // the latest progress line from the agents working on the current step
  const runningAgents = STEPS[Math.min(stepIndex, STEPS.length - 1)].agents;
  const latest = [...events]
    .reverse()
    .find((e) => (e.type === "agent_done" || e.type === "risk_found" || e.type === "agent_start") && e.agent && runningAgents.some((a) => e.agent!.startsWith(a)));

  const send = async (v: string) => {
    setSending(true);
    setSalaryError(null);
    try {
      await analysis.confirm(v);
      setValue(v);
      setEditing(false);
    } catch (e) {
      setSalaryError(serverAway(e) ? T.ocrNotSent : e instanceof ApiError && e.status === 409 ? T.ocrLate : T.ocrBad);
    } finally {
      setSending(false);
    }
  };

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    const amount = parseAmount(draft);
    if (amount) void send(amount.toLocaleString("en-US"));
    else setSalaryError(T.ocrBad);
  };

  const head = (
    <header className={styles.resultHead}>
      <button type="button" className={styles.backBtn} aria-label={T.back[lang]} title={T.back[lang]} onClick={onBack}>
        <Icon name="arrowLeft" size={24} strokeWidth={2.25} />
      </button>
    </header>
  );

  if (status === "error") {
    const code = analysis.errorCode ?? (error === "offline" ? "offline" : "failed");
    const copy = ERRORS[code];
    const detail = errorDetail(error, code);
    const retry = () => (code === "offline" && analysis.jobId ? analysis.resume(analysis.jobId) : SAME_AGAIN.includes(code) ? onAgain() : onBack());
    const act = (a: ErrorAction, primary: boolean) => {
      const cls = primary ? styles.btnMain : styles.btnOutline;
      if (a === "photo")
        return (
          <button key={a} type="button" className={cls} onClick={() => photoInput.current?.click()}>
            <span className={styles.withIcon}>
              <Icon name="camera" size={20} strokeWidth={2} />
              {ERROR_UI.photo[lang]}
            </span>
          </button>
        );
      return (
        <button key={a} type="button" className={cls} onClick={a === "sample" ? onSample : retry}>
          {ERROR_UI[a][lang]}
        </button>
      );
    };
    return (
      <div className={styles.screen}>
        {head}
        <div className={styles.analyzingBody}>
          <div className={styles.intro}>
            <h1 ref={heading} tabIndex={-1} className={styles.h2}>
              {copy.title[lang]}
            </h1>
            <p className={styles.subtle}>{copy.body[lang]}</p>
            {detail && (
              <details className={styles.errorDetails}>
                <summary>{ERROR_UI.details[lang]}</summary>
                <p lang="en">{detail}</p>
              </details>
            )}
          </div>
          <div className={styles.nextArea}>
            {copy.actions.map((a, i) => act(a, i === 0))}
            {copy.actions.includes("photo") && (
              <input
                ref={photoInput}
                type="file"
                accept="image/*"
                capture="environment"
                className={styles.visuallyHidden}
                tabIndex={-1}
                aria-hidden="true"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (f) onPhoto(f);
                }}
              />
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.screen}>
      {head}
      <div className={styles.analyzingBody}>
        <div className={styles.intro}>
          <h1 ref={heading} tabIndex={-1} className={styles.h2}>
            {done ? T.titleDone[lang] : T.title[lang]}
          </h1>
          <span className={styles.subtle} aria-live="polite">
            {trouble ? T[trouble][lang] : opening ? T.opening[lang] : done ? T.etaDone[lang] : (eta?.[lang] ?? T.eta[lang])}
          </span>
          {(sampleTitle || name) && <span className={styles.fileName}>{sampleTitle ? sampleTitle[lang] : name}</span>}
        </div>

        <div
          className={styles.track}
          role="progressbar"
          aria-label={T.progressLabel[lang]}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
        >
          <div className={styles.trackFill} style={{ width: `${pct}%` }} />
        </div>

        <ol className={styles.steps} aria-live="polite">
          {STEPS.map((step, i) => {
            const state = stepsDone.includes(step.id) ? "done" : i === stepIndex ? "run" : "wait";
            const label = state === "done" ? step.done[lang] : step.running[lang];
            return (
              <li key={step.id} className={styles.step} data-state={state}>
                <span className={styles.stepDot} aria-hidden="true">
                  {state === "done" ? <Icon name="check" size={16} strokeWidth={3} /> : state === "run" ? <span className={styles.runDot} /> : null}
                </span>
                <span>{state === "wait" ? label.replace(/…$/, "") : label}</span>
              </li>
            );
          })}
        </ol>

        {deviceOcr !== null && (
          <p className={styles.liveFeed} aria-live="polite">
            <span className={styles.liveDot} aria-hidden="true" />
            <span className={styles.liveAgent}>
              {T.deviceOcr[lang]} · {Math.round(deviceOcr * 100)}%
            </span>{" "}
            {T.deviceOcrNote[lang]}
          </p>
        )}

        {!done && run.wage && (
          <p className={styles.earlyMoney}>
            {T.takeHome[lang]}{" "}
            <b>
              {/* money keeps the contract's digits, as on the result */}
              {run.wage.currency} {money(run.wage.net)}
            </b>{" "}
            · {T.lawChecking[lang]}
          </p>
        )}

        {!done && latest && (
          <p className={styles.liveFeed} aria-live="polite">
            <span className={styles.liveDot} aria-hidden="true" />
            <span className={styles.liveAgent}>{tickerLine(latest, lang).agent}</span> {tickerLine(latest, lang).text}
          </p>
        )}

        {ocrCheck && (
          <section className={styles.ocrCard} data-confirmed={confirmed} aria-labelledby="ocr-title">
            <h2 id="ocr-title" className={styles.ocrTitle}>
              <Icon name="alert" size={20} strokeWidth={2.25} />
              {T.ocrTitle[lang]}
            </h2>
            <p className={styles.ocrBody}>
              {T.ocrBody[lang]}{" "}
              <span className={styles.subtle}>
                ({T.ocrLowConf[lang]}: {formatNumber(Math.round(ocrCheck.confidence * 100), lang)}%)
              </span>
            </p>

            {editing && !confirmed ? (
              <form className={styles.ocrEdit} onSubmit={save}>
                <label htmlFor="ocr-input">{T.ocrInput[lang]}</label>
                <div className={styles.ocrInputRow}>
                  <span aria-hidden="true">{ocrCheck.currency}</span>
                  <input
                    id="ocr-input"
                    className={styles.ocrInput}
                    inputMode="decimal"
                    autoComplete="off"
                    autoFocus
                    aria-invalid={!!salaryError}
                    aria-describedby={salaryError ? "ocr-error" : undefined}
                    value={draft}
                    onChange={(e) => setDraft(amountChars(e.target.value))}
                  />
                </div>
                <button type="submit" className={styles.btnSolid} disabled={sending}>
                  {T.ocrSave[lang]}
                </button>
              </form>
            ) : (
              <>
                <span className={styles.ocrValue}>
                  {ocrCheck.currency} {shown}
                </span>
                <div className={styles.twoUp}>
                  <button
                    type="button"
                    className={styles.btnSolid}
                    data-confirmed={confirmed}
                    aria-pressed={confirmed}
                    disabled={sending || confirmed}
                    onClick={() => void send(shown)}
                  >
                    {confirmed ? (
                      <span className={styles.withIcon}>
                        <Icon name="check" size={18} strokeWidth={2.5} />
                        {T.ocrConfirmed[lang]}
                      </span>
                    ) : (
                      T.ocrYes[lang]
                    )}
                  </button>
                  <button
                    type="button"
                    className={styles.btnOutline}
                    disabled={sending || confirmed}
                    onClick={() => {
                      setDraft(shown);
                      setSalaryError(null);
                      setEditing(true);
                    }}
                  >
                    {T.ocrFix[lang]}
                  </button>
                </div>
              </>
            )}
            {salaryError && (
              <p id="ocr-error" className={styles.formError} role="alert">
                <Icon name="alert" size={18} strokeWidth={2.25} />
                {salaryError[lang]}
              </p>
            )}
          </section>
        )}

        <div className={styles.nextArea}>
          {ocrCheck && !confirmed && <p className={styles.hint}>{T.ocrNeeded[lang]}</p>}
          <button type="button" className={styles.btnMain} disabled={!canContinue} onClick={onResult}>
            <span className={styles.withIcon}>
              {T.seeResult[lang]}
              <Icon name="arrowRight" size={20} strokeWidth={2.25} />
            </span>
          </button>
        </div>
      </div>
    </div>
  );
}
