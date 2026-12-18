"use client";

/* Law-change alerts in Counsel (spec 32): a banner over a result whose cited section changed since the check, the
   word diff of the stored text against today's, and a re-check of only the touched claims through the 4 gates. */

import { useEffect, useState } from "react";
import { api, type AnalysisResult, type LawChange, type LawDiff } from "@/lib/api";
import { isCheckable, isDemo, LAW_ALERT as T, wordDiff } from "@/lib/lawAlerts";
import { Icon } from "@/components/shared/Icons";
import s from "./lawChange.module.css";

const LANG = "en" as const;

const when = (t: number) => new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export function LawChangeBanner({
  result,
  changes,
  onReverified,
}: {
  result: AnalysisResult;
  changes: LawChange[];
  /** reload the result and the alerts after a re-check */
  onReverified: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  if (changes.length === 0) {
    if (!result.reverified_at) return null;
    return (
      <div className={s.done} role="status">
        <Icon name="shieldCheck" size={18} />
        <span>
          {T.checked(when(result.reverified_at), result.reverified_claims?.length ?? 0, LANG)} {T.memoOlder[LANG]}
        </span>
      </div>
    );
  }

  const byCitation = new Map<string, LawChange[]>();
  for (const c of changes) byCitation.set(c.citation_id, [...(byCitation.get(c.citation_id) ?? []), c]);
  const checkable = changes.some(isCheckable);
  const upstreamOnly = !checkable;

  const recheck = async () => {
    setBusy(true);
    setFailed(false);
    try {
      await api.reverify(result.job_id);
      await onReverified();
      setOpen(false);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className={s.banner} role="status" aria-labelledby="law-change-title" data-demo={changes.some(isDemo) || undefined}>
      <div className={s.head}>
        <span className={s.icon} aria-hidden="true">
          <Icon name="bell" size={18} />
        </span>
        <div className={s.text}>
          <h2 id="law-change-title" className={s.title}>
            {T.title[LANG]}:{" "}
            {[...byCitation.values()].map((cs, i) => (
              <span key={cs[0].citation_id}>
                {i > 0 && " · "}
                {cs[0].name[LANG]}
              </span>
            ))}
          </h2>
          {changes.some((c) => c.source === "demo_rebuilt") && <p className={s.label}>{T.demoRebuilt[LANG]}</p>}
          {changes.some((c) => c.source === "demo_simulated") && <p className={s.label}>{T.demoSimulated[LANG]}</p>}
          {changes.some((c) => c.source === "upstream") && <p className={s.note}>{T.upstream[LANG]}</p>}
          {failed && (
            <p className={s.error} role="alert">
              {T.failed[LANG]}
            </p>
          )}
        </div>
      </div>
      <div className={s.actions}>
        <button type="button" className={s.secondary} aria-expanded={open} aria-controls="law-diffs" onClick={() => setOpen((o) => !o)}>
          {open ? T.hide[LANG] : T.see[LANG]}
        </button>
        <button type="button" className={s.primary} onClick={recheck} disabled={busy || upstreamOnly} aria-disabled={busy || upstreamOnly}>
          <Icon name="repeat" size={16} />
          {busy ? T.checking[LANG] : T.recheck[LANG]}
        </button>
      </div>
      {open && (
        <div id="law-diffs" className={s.diffs}>
          {[...byCitation.values()].map((cs) => (
            <DiffView key={cs[0].citation_id} jobId={result.job_id} change={cs[0]} simulated={cs.some((c) => c.source === "demo_simulated")} />
          ))}
        </div>
      )}
    </section>
  );
}

function DiffView({ jobId, change, simulated }: { jobId: string; change: LawChange; simulated: boolean }) {
  const [diff, setDiff] = useState<LawDiff | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    let cancelled = false;
    api.lawDiff(jobId, change.citation_id).then(
      (d) => !cancelled && setDiff(d),
      () => !cancelled && setError(true),
    );
    return () => {
      cancelled = true;
    };
  }, [jobId, change.citation_id]);
  if (error) return <p className={s.error}>{T.failed[LANG]}</p>;
  if (!diff) return <p className={s.note}>…</p>;
  const lang = diff.new?.lang ?? diff.old.lang;
  return (
    <article className={s.diff} aria-label={change.name[LANG]}>
      <h3 className={s.diffTitle}>{change.name[LANG]}</h3>
      {diff.new === null ? (
        <p className={s.note}>{T.gone[LANG]}</p>
      ) : simulated ? (
        <>
          <p className={s.diffLabel}>{T.today[LANG]}</p>
          <p className={s.law} lang={lang}>
            {diff.new.text}
          </p>
        </>
      ) : (
        <>
          <p className={s.diffLabel}>
            {T.checkedAgainst[LANG]} → {T.today[LANG]} · <del>{T.removed[LANG]}</del> · <ins>{T.added[LANG]}</ins>
          </p>
          <p className={s.law} lang={lang}>
            {wordDiff(diff.old.text, diff.new.text).map((p, i) =>
              p.kind === "same" ? <span key={i}>{p.text}</span> : p.kind === "del" ? <del key={i}>{p.text}</del> : <ins key={i}>{p.text}</ins>,
            )}
          </p>
        </>
      )}
      {diff.sources.includes("demo_rebuilt") && diff.new && diff.new.amendment_notes.length > 0 && (
        <>
          <p className={s.diffLabel}>{T.notes[LANG]}</p>
          <ul className={s.notes}>
            {diff.new.amendment_notes.map((n, i) => (
              <li key={i} lang="bn">
                {n}
              </li>
            ))}
          </ul>
        </>
      )}
    </article>
  );
}
