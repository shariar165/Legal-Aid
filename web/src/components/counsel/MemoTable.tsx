"use client";

/* The memo at a glance (spec 29 step 5.2): one row per risk, so the whole list fits on the first screen at 1440 px.
 * A row opens its card below; the law is the short desk label of the first citation that stands, with its
 * ratification badge. */

import type { AnalysisResult, Risk } from "@/lib/api";
import { RatifyBadge } from "@/components/shared/RatifyBadge";
import { Icon } from "@/components/shared/Icons";
import { isNonObvious, SEVERITY_LABEL } from "./format";
import styles from "./counsel.module.css";

export function MemoTable({ result, risks, number, onJump }: { result: AnalysisResult; risks: Risk[]; number: (r: Risk) => number; onJump: (id: string) => void }) {
  if (!risks.length) return null;
  const clauseNo = (id: string) => {
    const c = result.document.clauses.find((x) => x.id === id);
    return c ? String(c.index + 1) : id;
  };
  return (
    <div className={styles.memoTableWrap}>
      <table className={styles.memoTable}>
        <caption className={styles.srOnly}>Every risk in this memo, most serious first</caption>
        <colgroup>
          <col />
          <col />
          <col />
          <col />
          <col />
          <col />
          <col />
        </colgroup>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Risk</th>
            <th scope="col">Severity</th>
            <th scope="col">Clause</th>
            <th scope="col">Law</th>
            <th scope="col">Fix</th>
            <th scope="col">
              <span title="Not caught by a playbook rule: found by the Adversary, the wage arithmetic or the policy check">Non-obvious</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {risks.map((r) => {
            const law = result.ledger.find((v) => v.claim.risk_id === r.id && v.verdict !== "dropped" && v.section);
            return (
              <tr key={r.id} data-sev={r.severity}>
                <td className={styles.mtNum}>{number(r)}</td>
                <th scope="row">
                  <button type="button" className={styles.mtRisk} onClick={() => onJump(r.id)}>
                    {r.title.en}
                  </button>
                </th>
                <td>
                  <span className={styles.sevPill} data-sev={r.severity}>
                    {SEVERITY_LABEL[r.severity]}
                  </span>
                </td>
                <td className={styles.mtClause}>{r.clause_ids.length ? r.clause_ids.map(clauseNo).join(", ") : "–"}</td>
                <td className={styles.mtLaw}>
                  {law ? (
                    <>
                      {result.citation_short?.[law.claim.citation_id]?.en ?? law.claim.citation_id}
                      <RatifyBadge r={result.ratification?.[law.claim.citation_id]} />
                    </>
                  ) : (
                    "–"
                  )}
                </td>
                <td className={styles.mtFix} title={r.action.en || undefined}>
                  {r.action.en || "–"}
                </td>
                <td className={styles.mtNo}>
                  {isNonObvious(r) ? (
                    <>
                      <Icon name="check" size={16} />
                      <span className={styles.srOnly}>yes</span>
                    </>
                  ) : (
                    <span className={styles.srOnly}>no</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
