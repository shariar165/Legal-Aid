"use client";

import { useState } from "react";
import type { AnalysisResult, Clause, MemoIssue, Risk, Verification } from "@/lib/api";
import { BenchVerdict, CouncilFaces, MemberVotes } from "./Council";
import { citeLabel, isNonObvious, SEVERITY_LABEL } from "./format";
import { copyText } from "@/lib/copyText";
import { Icon } from "@/components/shared/Icons";
import { RatifyBadge } from "@/components/shared/RatifyBadge";
import styles from "./counsel.module.css";

interface Props {
  risk: Risk;
  index: number;
  issue: MemoIssue | undefined;
  rows: Verification[];
  clauses: Clause[];
  /** who is bound by each cited international instrument (spec 29 step 2.1) */
  ratification?: AnalysisResult["ratification"];
  active: boolean;
  /** spec 29 step 5.2: after the first three, a card shows its title, severity and action until opened (print shows all) */
  compact?: boolean;
  onAskCouncil: () => void;
  onClause: (clauseId: string) => void;
}

/* One risk: what is wrong, what to do, and the law behind it. Everything else sits behind "Details". */
export function RiskCard({ risk, index, issue, rows, clauses, ratification, active, compact = false, onAskCouncil, onClause }: Props) {
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const folded = compact && !expanded && !active;
  const nonObvious = isNonObvious(risk);
  const [copied, setCopied] = useState(false);
  const laws = rows.filter((v) => v.section && v.verdict !== "dropped");
  const [allLaws, setAllLaws] = useState(false);
  const LAWS_SHOWN = 3; // spec 29 step 5.2: the strongest citations first; the rest one click away, and in print
  const detailsId = `risk-details-${risk.id}`;

  return (
    <article
      id={`risk-${risk.id}`}
      className={styles.risk}
      data-sev={risk.severity}
      data-active={active}
      data-folded={folded || undefined}
      aria-labelledby={`risk-title-${risk.id}`}
    >
      {/* spec 34.6: one line, the number and the severity; the origin only when it adds something */}
      <header className={styles.riskHead}>
        <span className={styles.riskNum}>Risk {index}</span>
        <span className={styles.sev} data-sev={risk.severity}>
          <span className={styles.sevDot} data-sev={risk.severity} />
          {SEVERITY_LABEL[risk.severity]}
        </span>
        {risk.origin === "policy" && (
          <span className={styles.riskOrigin}>
            <Icon name="file" size={14} />
            Employer&apos;s own policy
          </span>
        )}
      </header>

      <h3 id={`risk-title-${risk.id}`} className={styles.riskTitle}>
        {risk.title.en}
      </h3>
      {folded && (
        <div className={styles.foldLine}>
          <p>{risk.action.en || risk.finding}</p>
          <button type="button" className={styles.quietBtn} aria-expanded={false} onClick={() => setExpanded(true)}>
            Open this risk
            <Icon name="chevronDown" size={15} />
          </button>
        </div>
      )}
      {/* folded: hidden on screen, printed in full */}
      <div className={styles.riskBody} data-folded={folded || undefined}>
        <p className={styles.riskBn} lang="bn">
          {risk.title.bn}
        </p>
        <p className={styles.finding}>{risk.finding}</p>
        {/* spec 34.6: "Non-obvious" labels the why line, which is plain text; the action is the card's one tinted box */}
        {nonObvious && (
          <p className={styles.whyLine}>
            <b>
              <Icon name="sparkle" size={14} />
              Non-obvious{risk.why_non_obvious ? ":" : ""}
            </b>{" "}
            {risk.why_non_obvious}
          </p>
        )}

        {risk.action.en && (
          <div className={styles.todo}>
            <Icon name="checkCircle" size={18} />
            <p>
              <b>Recommended action</b>
              {risk.action.en}
            </p>
          </div>
        )}

        {/* one meta line: the law, then the council (its wording, and a flag when review is advised); the buttons
            share the row when it has room */}
        <div className={styles.riskFoot}>
          {laws.length > 0 && (
            <span className={styles.citeList} role="group" aria-label="Legal basis">
              {laws.map((v, i) => (
                <a
                  key={v.claim.id}
                  data-extra={(!allLaws && i >= LAWS_SHOWN) || undefined}
                  href={v.section!.url || undefined}
                  target="_blank"
                  rel="noreferrer"
                  className={styles.citeChip}
                  data-verdict={v.verdict}
                  title={v.verdict === "verified" ? "Passed all four checks" : "Passed with a warning"}
                >
                  <Icon name={v.verdict === "verified" ? "check" : "alert"} size={13} />
                  {citeLabel(v.section!)}
                  <RatifyBadge r={ratification?.[v.claim.citation_id]} />
                  <Icon name="external" size={12} className={styles.extIcon} />
                </a>
              ))}
              {laws.length > LAWS_SHOWN && (
                <button type="button" className={styles.moreLaws} aria-expanded={allLaws} onClick={() => setAllLaws((v) => !v)}>
                  {allLaws ? "Show fewer" : `${laws.length - LAWS_SHOWN} more`}
                </button>
              )}
            </span>
          )}
          {risk.bench && (
            <span className={styles.councilVote} title={risk.bench.majority_opinion}>
              <CouncilFaces size={20} />
              <span>
                <span className={styles.srOnly}>Council: </span>
                <BenchVerdict bench={risk.bench} />
                {risk.bench.human_review && (
                  <span className={styles.reviewFlag}>
                    <Icon name="flag" size={14} />
                    Lawyer review advised
                  </span>
                )}
              </span>
            </span>
          )}
          <span className={styles.riskActions}>
            <button type="button" className={styles.secondaryBtn} onClick={onAskCouncil}>
              <Icon name="message" size={15} />
              Discuss with the council
            </button>
            <button type="button" className={styles.quietBtn} aria-expanded={open} aria-controls={detailsId} onClick={() => setOpen((o) => !o)}>
              {open ? "Hide details" : "Show details"}
              <Icon name="chevronDown" size={15} className={styles.chevron} />
            </button>
          </span>
        </div>

        {open && (
          <div id={detailsId} className={styles.riskDetails}>
            {clauses.length > 0 && (
              <section>
                <h4>In the contract</h4>
                {clauses.map((c) => (
                  <blockquote key={c.id} className={styles.quote}>
                    <span>{c.text}</span>
                    <button type="button" className={styles.linkBtn} onClick={() => onClause(c.id)}>
                      Show in the contract <Icon name="arrowRight" size={14} />
                    </button>
                  </blockquote>
                ))}
              </section>
            )}

            {risk.why_non_obvious && !nonObvious && (
              <section>
                <h4>Why it is easy to miss</h4>
                <p>{risk.why_non_obvious}</p>
              </section>
            )}
            {risk.clash && (
              <section>
                <h4>Valid abroad, void in Bangladesh</h4>
                <p>{risk.clash}</p>
              </section>
            )}

            {risk.mitigation_clause && (
              <section className={styles.mitigation}>
                <div className={styles.mitHead}>
                  <h4>Suggested replacement clause</h4>
                  <button
                    type="button"
                    className={styles.quietBtn}
                    data-size="sm"
                    onClick={() => {
                      void copyText(risk.mitigation_clause).then((ok) => {
                        setCopied(ok);
                        setTimeout(() => setCopied(false), 2000);
                      });
                    }}
                  >
                    <Icon name={copied ? "check" : "copy"} size={14} />
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
                <p>{risk.mitigation_clause}</p>
              </section>
            )}

            {risk.bench && (
              <section>
                <h4>How the council voted</h4>
                <MemberVotes bench={risk.bench} />
                <p>{risk.bench.majority_opinion}</p>
                {risk.bench.dissent && (
                  <p className={styles.dissent}>
                    <b>Dissent.</b> {risk.bench.dissent}
                  </p>
                )}
              </section>
            )}

            {issue && (
              <section>
                <h4>Legal analysis</h4>
                <dl className={styles.irac}>
                  <dt>Issue</dt>
                  <dd>{issue.issue}</dd>
                  <dt>Rule</dt>
                  <dd>{issue.rule}</dd>
                  <dt>Application</dt>
                  <dd>{issue.application}</dd>
                  <dt>Conclusion</dt>
                  <dd>{issue.conclusion}</dd>
                </dl>
              </section>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
