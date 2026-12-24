"use client";

/* The memo at a glance (spec 29 step 5.2): one group of rows per risk, its fix on a line of its own so nothing is cut
 * (spec 36). A title opens its card below; the law is the short desk label of the first citation that stands, with its
 * ratification badge. On a phone each risk is a small card. */

import type { AnalysisResult, Risk } from "@/lib/api";
import { RatifyBadge } from "@/components/shared/RatifyBadge";
import { Icon } from "@/components/shared/Icons";
import { clauseRefs, clauseShort } from "@/lib/labels";
import { isNonObvious, SEVERITY_LABEL } from "./format";
import styles from "./counsel.module.css";

export function MemoTable({ result, risks, number, onJump }: { result: AnalysisResult; risks: Risk[]; number: (r: Risk) => number; onJump: (id: string) => void }) {
  if (!risks.length) return null;
  const refs = clauseRefs(result.document.clauses);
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
        </colgroup>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Risk and fix</th>
            <th scope="col">Severity</th>
            <th scope="col">Clause</th>
            <th scope="col">Law</th>
          </tr>
        </thead>
        {risks.map((r) => {
          const law = result.ledger.find((v) => v.claim.risk_id === r.id && v.verdict !== "dropped" && v.section);
          return (
            <tbody key={r.id} data-sev={r.severity}>
              <tr>
                <td className={styles.mtNum} rowSpan={r.action.en ? 2 : 1}>
                  {number(r)}
                </td>
                <th scope="rowgroup">
                  <button type="button" className={styles.mtRisk} onClick={() => onJump(r.id)}>
                    {r.title.en}
                  </button>
                </th>
                <td data-label="Severity">
                  <span className={styles.mtPills}>
                    <span className={styles.sevPill} data-sev={r.severity}>
                      {SEVERITY_LABEL[r.severity]}
                    </span>
                    {isNonObvious(r) && (
                      <span className={styles.mtNo} title="Not caught by a playbook rule: found by the Adversary, the wage arithmetic or the policy check">
                        <Icon name="check" size={12} />
                        Non-obvious
                      </span>
                    )}
                  </span>
                </td>
                <td data-label="Clause">
                  {r.clause_ids.length
                    ? r.clause_ids.map((id, i) => (
                        <span key={id} className={styles.mtClause}>
                          {clauseShort(refs.get(id))}
                          {i < r.clause_ids.length - 1 && ", "}
                        </span>
                      ))
                    : "–"}
                </td>
                <td data-label="Law">
                  {law ? (
                    <span className={styles.mtLaw}>
                      {result.citation_short?.[law.claim.citation_id]?.en ?? law.claim.citation_id}
                      <RatifyBadge r={result.ratification?.[law.claim.citation_id]} />
                    </span>
                  ) : (
                    "–"
                  )}
                </td>
              </tr>
              {r.action.en && (
                <tr>
                  <td className={styles.mtFix} colSpan={4}>
                    <b>Fix:</b> {r.action.en}
                  </td>
                </tr>
              )}
            </tbody>
          );
        })}
      </table>
    </div>
  );
}
