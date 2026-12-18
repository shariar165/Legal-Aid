"use client";

/* /docs "Coverage" (spec 33 step 3.5): the countries × rules matrix, sections per country and the samples and gold
   documents behind each, read live from GET /api/coverage. Nothing here is typed by hand. */

import { useEffect, useState } from "react";
import { api, type Coverage as CoverageData, type CoverageCell } from "@/lib/api";
import s from "./docs.module.css";

const RULE_NAME: Record<string, string> = {
  "PB-PASSPORT": "Passport kept",
  "PB-RECRUIT-FEE": "Recruitment fee",
  "PB-MIN-WAGE": "Minimum wage",
  "PB-DEDUCTION-CAP": "Deduction cap",
  "PB-HOURS": "Working hours",
  "PB-RETURN-TICKET": "Ticket home",
  "PB-END-OF-SERVICE": "End of service",
};

function Cell({ cell, rule, country }: { cell: CoverageCell | undefined; rule: string; country: string }) {
  if (!cell || cell.status === "missing") {
    return (
      <td className={s.covMissing} title={cell?.reason ?? "No anchored section yet"}>
        <span aria-hidden="true">–</span>
        <span className={s.srOnly}>{`${country}, ${rule}: missing`}</span>
      </td>
    );
  }
  if (cell.status === "ok") {
    return (
      <td className={s.covOk} title={cell.anchors.join(", ")}>
        <span aria-hidden="true">✓</span>
        <span className={s.srOnly}>{`${country}, ${rule}: covered by ${cell.anchors.join(", ")}`}</span>
      </td>
    );
  }
  return (
    <td className={s.covNa}>
      {cell.source ? (
        <a href={cell.source} target="_blank" rel="noreferrer" title={cell.reason}>
          n/a<span className={s.srOnly}>{`: ${country}, ${rule}. ${cell.reason}`}</span>
        </a>
      ) : (
        <span title={cell.reason}>n/a</span>
      )}
    </td>
  );
}

export function Coverage() {
  const [data, setData] = useState<CoverageData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    api.coverage().then(
      (d) => alive && setData(d),
      (e: unknown) => alive && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      alive = false;
    };
  }, []);

  if (error) return <p className={s.notice}>The backend did not answer ({error}).</p>;
  if (!data) return <p className={s.notice}>Loading coverage…</p>;
  const t = data.totals;
  return (
    <>
      <p>
        {t.sections.toLocaleString()} sections: {t.bangladesh_sections.toLocaleString()} Bangladesh, {t.destination_sections} from {data.destinations.length}{" "}
        destination countries and {t.other_sections} international, EU and company texts. Of {t.cells} rule cells, {t.cells_ok} are anchored on a
        verbatim section, {t.cells_na} have no such law at the source (linked), and {t.cells_missing} are not covered yet. {t.samples} samples and{" "}
        {t.gold_docs} gold documents.
      </p>
      {/* it scrolls sideways on a phone, so a keyboard must be able to reach it (spec 29 step 1.6) */}
      <div className={s.tableWrap} tabIndex={0} role="region" aria-label="Coverage by destination country">
        <table className={`${s.table} ${s.covTable}`}>
          <caption className={s.srOnly}>Rules anchored on each destination country&apos;s law, with sections, samples and gold documents</caption>
          <thead>
            <tr>
              <th scope="col">Country</th>
              {data.rules.map((r) => (
                <th scope="col" key={r.id} title={r.id + (r.flag ? ` (behind ${r.flag})` : "")}>
                  {RULE_NAME[r.id] ?? r.id}
                </th>
              ))}
              <th scope="col" className={s.num}>
                Sections
              </th>
              <th scope="col" className={s.num}>
                Samples
              </th>
              <th scope="col" className={s.num}>
                Gold
              </th>
            </tr>
          </thead>
          <tbody>
            {data.destinations.map((d) => (
              <tr key={d.code}>
                <th scope="row" title={d.law}>
                  {d.name.en}
                </th>
                {data.rules.map((r) => (
                  <Cell key={r.id} cell={d.cells[r.id]} rule={RULE_NAME[r.id] ?? r.id} country={d.name.en} />
                ))}
                <td className={s.num}>{d.sections}</td>
                <td className={s.num}>{d.samples.length}</td>
                <td className={s.num}>{d.gold.length}</td>
              </tr>
            ))}
            <tr>
              <th scope="row">Bangladesh</th>
              <td colSpan={data.rules.length} className={s.covNote}>
                {data.bangladesh.acts.length} Bangladesh acts in the corpus
              </td>
              <td className={s.num}>{data.bangladesh.sections.toLocaleString()}</td>
              <td className={s.num}>{data.bangladesh.samples.length}</td>
              <td className={s.num}>{data.bangladesh.gold.length}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className={s.covKey}>✓ anchored on a verbatim section · n/a no such law at the source (open for the source) · – not covered yet</p>
    </>
  );
}
