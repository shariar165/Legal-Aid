/* How things are written on screen, in both languages: digits, the contract's own clause numbers, a bench vote, how the
 * memo's citations fared (spec 36).
 *
 * Pure functions with type imports only, like caseRoom.ts, so npm test runs this file as it is. */

import type { AnalysisResult, BenchOpinion, BenchResult, Clause, Risk, Severity, Verdict } from "./api";
import type { L10n, Lang } from "./citizen/i18n";

/* ------------------------------------------------------------------ digits */

const BN = "০১২৩৪৫৬৭৮৯";

/** 123 → ১২৩ */
export const bnDigits = (text: string | number): string => String(text).replace(/[0-9]/g, (d) => BN[Number(d)]);

/** ১২৩ → 123 */
export const latinDigits = (text: string): string => text.replace(/[০-৯]/g, (d) => String(BN.indexOf(d)));

/** the reader's digits */
const digits = (text: string | number, lang: Lang) => (lang === "bn" ? bnDigits(text) : String(text));

/** What an amount box keeps of what was typed or pasted: digits in either script, a decimal point, thousands commas.
 *  (`<input type="number">` drops Bangla digits without a word, so amounts are text inputs.) */
export const amountChars = (text: string): string => text.replace(/[^0-9০-৯.,]/g, "");

/** "২,৫০০" → 2500; null when it is empty or not one number */
export function parseAmount(text: string): number | null {
  const plain = latinDigits(text).replace(/[,\s]/g, "");
  return /^(\d+(\.\d*)?|\.\d+)$/.test(plain) ? Number(plain) : null;
}

export const SEVERITY_NAME: Record<Severity, L10n> = {
  critical: { bn: "সংকটজনক", en: "Critical" },
  high: { bn: "উচ্চ", en: "High" },
  medium: { bn: "মাঝারি", en: "Medium" },
  low: { bn: "নিম্ন", en: "Low" },
};
const SEVERITY_ORDER: Severity[] = ["low", "medium", "high", "critical"];

/* ------------------------------------------------------------------ clauses */

/* The backend's ids (C1, C2…) count every piece of the document, the title included, so the clause a contract numbers
   "4." is C5. People see the contract's own number only. The patterns follow CLAUSE_START in ingestion.py. */
const OWN_NO = /^\s*(?:(?:clause|article)\s+(\d{1,3})\b|(\d{1,3}(?:\.\d{1,2}){1,2})\s+\S|(\d{1,3})\s*[.)]|([০-৯]{1,3})\s*[.।)])/i;
const DIVISION = /^\s*(part|schedule|annex(?:ure)?|appendix)\s+([A-Z0-9]{1,3})\b/i;
const DIVISION_NAME: Record<string, L10n> = {
  part: { bn: "অংশ", en: "Part" },
  schedule: { bn: "তফসিল", en: "Schedule" },
  annex: { bn: "সংযুক্তি", en: "Annex" },
  annexure: { bn: "সংযুক্তি", en: "Annexure" },
  appendix: { bn: "পরিশিষ্ট", en: "Appendix" },
};

export interface ClauseRef {
  /** the contract's own number ("4", "12.3"), in Latin digits */
  no: string | null;
  /** the part or schedule it stands in, only where that number is used twice in the document (or for the heading itself) */
  division: { kind: string; id: string } | null;
}

/** What each clause is called, by id. */
export function clauseRefs(clauses: Clause[]): Map<string, ClauseRef> {
  const seen = new Map<string, number>();
  let division: ClauseRef["division"] = null;
  let last: ClauseRef | null = null;
  const refs = clauses.map((c): ClauseRef => {
    const head = c.text.match(DIVISION);
    if (head) {
      division = { kind: head[1].toLowerCase(), id: head[2].toUpperCase() };
      last = { no: null, division };
      return last;
    }
    const m = c.text.match(OWN_NO);
    if (m) {
      const no = latinDigits(m[1] ?? m[2] ?? m[3] ?? m[4]);
      seen.set(no, (seen.get(no) ?? 0) + 1);
      last = { no, division };
      return last;
    }
    return last ?? { no: null, division: null }; // the rest of a long clause that was cut, or the title and parties
  });
  const numbered = seen.size > 0;
  return new Map(
    clauses.map((c, i) => {
      const r = refs[i];
      if (r.no === null) return [c.id, !numbered && !r.division ? { no: String(c.index + 1), division: null } : r];
      return [c.id, { no: r.no, division: (seen.get(r.no) ?? 0) > 1 ? r.division : null }];
    }),
  );
}

/** "4", "Part B · 1", "Schedule 4"; the title and parties are "opening". For a list or a narrow cell. */
export function clauseShort(ref: ClauseRef | undefined, lang: Lang = "en"): string {
  const division = ref?.division ? `${DIVISION_NAME[ref.division.kind][lang]} ${ref.division.id}` : null;
  const no = ref?.no ? digits(ref.no, lang) : null;
  if (division || no) return [division, no].filter(Boolean).join(" · ");
  return lang === "bn" ? "শুরুর অংশ" : "opening";
}

/** "Clause 4", "Clause 1 · Part B", "Schedule 4", "Opening part" */
export function clauseName(ref: ClauseRef | undefined, lang: Lang = "en"): string {
  if (!ref?.no) return ref?.division ? clauseShort(ref, lang) : lang === "bn" ? "শুরুর অংশ" : "Opening part";
  const name = `${lang === "bn" ? "ধারা" : "Clause"} ${digits(ref.no, lang)}`;
  return ref.division ? `${name} · ${DIVISION_NAME[ref.division.kind][lang]} ${ref.division.id}` : name;
}

/* An ILO convention is written "C29" too: one of these numbers is a clause only after the word "clause". */
const CONVENTIONS = new Set("29 87 95 97 98 100 105 111 138 143 155 181 182 187 188 189 190".split(" "));
const CLAUSE_IDS =
  /(^|[^\w-])([Cc]lauses?\s+|ধারা\s+)?(C[0-9]{1,3}(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or|to|ও|এবং)\s+|\s*[&–/]\s*)C[0-9]{1,3})*)(?![\w-])(\s+(?=ধারা))?/g;

/** "Clause C5 and C9" → "Clause 4 and 8", "(C5)" → "(clause 4)": our ids inside a sentence a council member wrote. The
 *  result's own sentences come from the server this way already (naming.py, the same rules); an id the document does not
 *  have, and an ILO convention, stay as they are. */
export function withClauseNumbers(text: string, refs: Map<string, ClauseRef>): string {
  return text.replace(CLAUSE_IDS, (whole: string, before: string, word: string | undefined, list: string, bnAfter: string | undefined, at: number) => {
    const ids = list.match(/C[0-9]{1,3}/g) ?? [];
    if (ids.some((id) => !refs.has(id) || (CONVENTIONS.has(id.slice(1)) && !word))) return whole;
    const lang: Lang = word?.startsWith("ধারা") || /[\u0980-\u09ff]/.test(text.slice(Math.max(0, at - 12), at + whole.length + 12)) ? "bn" : "en";
    const numbered = ids.map((id) => refs.get(id)!.no !== null);
    const each = numbered.every(Boolean) ? "" : lang === "bn" ? "ধারা " : "clause "; // "the opening part and clause 4"
    const body = list.replace(/C[0-9]{1,3}/g, (id) => {
      const ref = refs.get(id)!;
      const division = ref.division ? `${DIVISION_NAME[ref.division.kind][lang]} ${ref.division.id}` : null;
      if (ref.no === null) return division ?? (lang === "bn" ? "শুরুর অংশ" : "the opening part");
      return each + digits(ref.no, lang) + (division ? ` (${division})` : "");
    });
    if (bnAfter) return `${before}${body}${numbered[numbered.length - 1] ? " নম্বর" : ""} `; // "C5 ধারায়" → "৪ নম্বর ধারায়"
    if (each) return before + (word?.startsWith("C") ? body[0].toUpperCase() + body.slice(1) : body);
    return before + (word ?? (lang === "bn" ? "ধারা " : ids.length > 1 ? "clauses " : "clause ")) + body;
  });
}

/* ------------------------------------------------------------------ bench */

/** the tally in words: "Supports 3–0", "৩–০ ভোটে সমর্থিত" */
const TALLY: Record<BenchOpinion["verdict"], (tally: string, lang: Lang) => string> = {
  supports: (n, lang) => (lang === "bn" ? `${n} ভোটে সমর্থিত` : `Supports ${n}`),
  neutral: (n, lang) => (lang === "bn" ? `${n} ভোটে নিরপেক্ষ` : `Neutral ${n}`),
  contradicts: (n, lang) => (lang === "bn" ? `${n} ভোটে বিপক্ষে` : `Contradicts ${n}`),
};

export interface BenchWords {
  verdict: string;
  severity: string | null;
  votes: string | null;
}

const lowestFirst = (opinions: BenchOpinion[]) =>
  opinions.map((o) => o.severity).sort((x, y) => SEVERITY_ORDER.indexOf(x) - SEVERITY_ORDER.indexOf(y));

/* One ruling in words, built from the opinions (spec 34.5), with the verdict and the severity kept apart:
   "Supports 3–0 · High (votes: Medium, High, Critical)", "Split 1–1–1 · not supported". The tally counts verdicts
   only, so judges who all support but rate severity differently never read as a lost "1–2" (bench.vote counts both).
   `votes` is null when every judge rated the same severity. */
export function benchWords(b: BenchResult, lang: Lang = "en"): BenchWords {
  const answered = b.opinions;
  const away = b.no_opinion?.length ?? 0;
  const missing = !away ? "" : lang === "bn" ? ` (${bnDigits(away)} জন মত দেননি)` : ` (${away} no opinion)`;
  if (b.quorum === false || b.agreement === "no_quorum" || answered.length < 2) {
    return { verdict: lang === "bn" ? "কোরাম হয়নি · একজন বিচারক যাচাই করেছেন" : "No quorum · single-judge check", severity: null, votes: null };
  }
  const tally = new Map<BenchOpinion["verdict"], number>();
  for (const o of answered) tally.set(o.verdict, (tally.get(o.verdict) ?? 0) + 1);
  const [top, n] = [...tally].sort((x, y) => y[1] - x[1])[0];
  if (n < 2) {
    const ones = digits(answered.map(() => "1").join("–"), lang);
    return { verdict: `${lang === "bn" ? "বিভক্ত" : "Split"} ${ones}${missing}`, severity: lang === "bn" ? "সমর্থিত নয়" : "not supported", votes: null };
  }
  const sevs = lowestFirst(answered);
  return {
    verdict: `${TALLY[top](digits(`${n}–${answered.length - n}`, lang), lang)}${missing}`,
    severity: SEVERITY_NAME[b.majority_severity][lang],
    votes: new Set(sevs).size > 1 ? sevs.map((s) => SEVERITY_NAME[s][lang]).join(", ") : null,
  };
}

/** Whether every judge who answered gave the same verdict on the law, and whether they also rated it alike. */
export function benchAgrees(b: BenchResult): { law: boolean; severity: boolean } {
  const quorum = b.quorum !== false && b.opinions.length > 1;
  const same = (key: "verdict" | "severity") => quorum && new Set(b.opinions.map((o) => o[key])).size === 1;
  return { law: same("verdict"), severity: same("severity") };
}

/** A serious risk flagged for a lawyer: the judges differ on what the law says, only on how serious it is, or (other)
 *  a judge was missing. */
export interface Dispute {
  risk: Risk;
  about: "law" | "severity" | "other";
  /** how they differ: "2–1 on the law", "Medium · High · High", "a judge gave no opinion" */
  how: string;
}

/** The flagged and split risks that are still in the memo, those disputed on the law first (spec 29 step 5.3). */
export function disputes(risks: Risk[]): Dispute[] {
  return risks
    .filter((r) => r.status !== "dropped" && r.bench && (r.bench.human_review || r.bench.agreement === "split"))
    .map((risk): Dispute => {
      const { opinions, no_opinion } = risk.bench!;
      const tally = [...new Set(opinions.map((o) => o.verdict))].map((v) => opinions.filter((o) => o.verdict === v).length).sort((x, y) => y - x);
      if (tally.length > 1) return { risk, about: "law", how: tally[0] < 2 ? "no majority on the law" : `${tally.join("–")} on the law` };
      const sevs = lowestFirst(opinions);
      if (new Set(sevs).size > 1) return { risk, about: "severity", how: sevs.map((s) => SEVERITY_NAME[s].en).join(" · ") };
      return { risk, about: "other", how: no_opinion?.length ? "a judge gave no opinion" : "flagged for a lawyer" };
    })
    .sort((x, y) => Number(y.about === "law") - Number(x.about === "law"));
}

/* ------------------------------------------------------------------ the memo's citations */

export interface MemoCitations {
  cited: number;
  /** passed all four gates */
  passed: number;
  /** passed with a warning (e.g. the quote differs a little from the statute's text) */
  warned: number;
  /** share of `cited` that no gate failed, 0-100; null when the memo cites nothing */
  pct: number | null;
}

/** Every citation in the memo, looked up in the ledger: counted, never assumed. */
export function memoCitations(result: Pick<AnalysisResult, "memo" | "ledger">): MemoCitations {
  const rank: Record<Verdict, number> = { verified: 2, partial: 1, dropped: 0 };
  const verdicts = result.memo.issues.flatMap((i) =>
    i.citation_ids.map((id) =>
      Math.max(0, ...result.ledger.filter((v) => v.claim.risk_id === i.risk_id && v.claim.citation_id === id).map((v) => rank[v.verdict])),
    ),
  );
  const passed = verdicts.filter((v) => v === 2).length;
  const warned = verdicts.filter((v) => v === 1).length;
  return { cited: verdicts.length, passed, warned, pct: verdicts.length ? Math.round((100 * (passed + warned)) / verdicts.length) : null };
}

/** "18 of 18 citations hold up", "2 of 2 citations hold up, 2 with a warning" */
export function memoCitationsLine(m: MemoCitations): string {
  return `${m.passed + m.warned} of ${m.cited} ${m.cited === 1 ? "citation holds" : "citations hold"} up${m.warned ? `, ${m.warned} with a warning` : ""}`;
}
