"use client";

/* The judges' walkthrough (spec 29 step 8.2): `?tour=1` on a Counsel result opens a small card with four stops, each
 * of which switches the view to where the proof is. It never changes the analysis; Close leaves the page as it is. */

import { useState } from "react";
import type { AnalysisResult } from "@/lib/api";
import { disputes } from "@/lib/labels";
import { GATES } from "./format";
import { citeShort } from "./desk/util";
import { Icon } from "@/components/shared/Icons";
import styles from "./tour.module.css";

export type TourView = "desk" | "checks-ledger" | "council" | "checks-ablation";

interface Stop {
  view: TourView;
  title: string;
  text: (r: AnalysisResult) => string;
}

const STOPS: Stop[] = [
  {
    view: "desk",
    title: "Told · paper · law",
    text: () =>
      "Each row of the Case Desk sets what the worker was told against what the contract says and what the law allows. Pick a row: the evidence file shows the clause, the statute text and the verdict of every check.",
  },
  {
    view: "checks-ledger",
    title: "A citation that was dropped",
    text: (r) => {
      const d = r.ledger.find((v) => v.verdict === "dropped");
      if (!d) return "Every legal claim goes through four checks before it can reach the memo; a claim that fails one is left out and shown here.";
      const failed = GATES.find((g) => d.gates.some((x) => x.gate === g.id && x.status === "fail"));
      return `Every legal claim goes through four checks before it can reach the memo. ${citeShort(r, d.claim.citation_id, "en")} failed ${failed ? `the check “${failed.short}”` : "one"}, so it was left out. Open the group marked “dropped” to see why.`;
    },
  },
  {
    view: "council",
    title: "How the council voted",
    text: (r) => {
      const n = disputes(r.risks).length;
      return `Three AI reviewers from different model families vote on every serious risk. ${n ? `Where they differ comes first: ${n} ${n === 1 ? "risk is" : "risks are"} listed above the chat, each with a flag for a human lawyer.` : "Any difference between them would be listed above the chat, with a flag for a human lawyer."}`;
    },
  },
  {
    view: "checks-ablation",
    title: "Against a plain chatbot",
    text: (r) =>
      r.ablation
        ? `The same question, asked of one plain prompt with no retrieval and no checks: ${r.ablation.supported} of its ${r.ablation.checkable} checkable citations hold up. Every citation in Jukti's memo went through the same checks, and one that fails is left out.`
        : "Run the same question through one plain prompt with no retrieval, and its citations through the same checks.",
  },
];

export function Tour({ result, onView, onClose }: { result: AnalysisResult; onView: (v: TourView) => void; onClose: () => void }) {
  const [i, setI] = useState(0);
  const stop = STOPS[i];
  const to = (n: number) => {
    setI(n);
    onView(STOPS[n].view);
  };
  return (
    <aside className={styles.tour} aria-labelledby="tour-title" aria-live="polite">
      <div className={styles.head}>
        <span className={styles.step}>
          Judge&apos;s tour · {i + 1} of {STOPS.length}
        </span>
        <button type="button" className={styles.close} aria-label="Close the tour" onClick={onClose}>
          <Icon name="x" size={18} />
        </button>
      </div>
      <h2 id="tour-title" className={styles.title}>
        {stop.title}
      </h2>
      <p className={styles.text}>{stop.text(result)}</p>
      <div className={styles.nav}>
        <button type="button" className={styles.back} disabled={i === 0} onClick={() => to(i - 1)}>
          Back
        </button>
        {i < STOPS.length - 1 ? (
          <button type="button" className={styles.next} onClick={() => to(i + 1)}>
            Next <Icon name="arrowRight" size={16} />
          </button>
        ) : (
          <button type="button" className={styles.next} onClick={onClose}>
            Done
          </button>
        )}
      </div>
    </aside>
  );
}
