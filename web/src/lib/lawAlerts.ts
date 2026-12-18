/* Law-change alerts (spec 32): the shared wording, the "text as of" date and the word diff. Statute text is never
   typed here: both sides of a diff come from the API verbatim (the saved snapshot and today's corpus record). */

import type { LawChange, Section } from "./api";
import { formatNumber, type L10n, type Lang } from "./citizen/i18n";

const BDLAWS = "bdlaws.minlaw.gov.bd";

const MONTHS: Record<Lang, string[]> = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  bn: ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"],
};

/** "15 Oct 2026" / "১৫ অক্টোবর ২০২৬" from the corpus's YYYY-MM-DD; the raw string if it is not one. */
export function formatDay(iso: string, lang: Lang): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  if (mo < 1 || mo > 12) return iso;
  const digits = (n: number) => formatNumber(n, lang).replace(/[,،]/g, "");
  return `${digits(d)} ${MONTHS[lang][mo - 1]} ${digits(y)}`;
}

/** Laws outside bdlaws change only when the corpus is rebuilt, so their citations carry the date their text was
    fetched (spec 32, decision 3). "Fetched", not "as of": a translation may be older than the day we took it (the Maldives'
    stops at September 2022). bdlaws sections have the freshness watch instead and get null. */
export function textAsOf(section: Pick<Section, "source" | "retrieved_at"> | null | undefined, lang: Lang): string | null {
  if (!section || !section.retrieved_at || section.source === BDLAWS) return null;
  const day = formatDay(section.retrieved_at, lang);
  return lang === "bn" ? `পাঠ সংগ্রহ: ${day}` : `text fetched ${day}`;
}

export const isDemo = (c: LawChange) => c.source === "demo_rebuilt" || c.source === "demo_simulated";
/** a change a re-check can settle; an upstream one waits for the corpus rebuild */
export const isCheckable = (c: LawChange) => c.source !== "upstream";

export const LAW_ALERT = {
  title: { en: "Law changed since this check", bn: "এই যাচাইয়ের পরে আইন বদলেছে" } as L10n,
  upstream: {
    en: "The official text changed; our copy has not been updated yet. Re-check once it is.",
    bn: "সরকারি পাঠ বদলেছে; আমাদের কপি এখনো হালনাগাদ হয়নি। হালনাগাদ হলে আবার যাচাই করুন।",
  } as L10n,
  demoRebuilt: {
    en: "Simulated change · old wording rebuilt from the official amendment note (Bangladesh Labour (Amendment) Act 2026, Act 43 of 2026)",
    bn: "অনুকরণ করা পরিবর্তন · পুরোনো শব্দ সরকারি সংশোধনী টীকা থেকে পুনর্গঠিত (বাংলাদেশ শ্রম (সংশোধন) আইন, ২০২৬, ২০২৬ সনের ৪৩ নং আইন)",
  } as L10n,
  demoSimulated: {
    en: "Simulated change for the demo · the earlier wording is not available",
    bn: "ডেমোর জন্য অনুকরণ করা পরিবর্তন · আগের শব্দ পাওয়া যায় না",
  } as L10n,
  see: { en: "See what changed", bn: "কী বদলেছে দেখুন" } as L10n,
  hide: { en: "Hide the changes", bn: "পরিবর্তন লুকান" } as L10n,
  recheck: { en: "Re-check these claims", bn: "এই দাবিগুলো আবার যাচাই করুন" } as L10n,
  checking: { en: "Re-checking…", bn: "আবার যাচাই হচ্ছে…" } as L10n,
  checked: (date: string, n: number, lang: Lang) =>
    lang === "bn"
      ? `${date} আবার যাচাই হয়েছে: ${formatNumber(n, lang)}টি দাবির ফল বদলেছে।`
      : `Re-checked ${date}: ${n} claim${n === 1 ? "" : "s"} changed verdict.`,
  memoOlder: {
    en: "The memo was written before the law change; re-run the analysis for a new memo.",
    bn: "আইন বদলানোর আগে মেমো লেখা হয়েছিল; নতুন মেমোর জন্য আবার বিশ্লেষণ করুন।",
  } as L10n,
  checkedAgainst: { en: "As checked", bn: "যাচাইয়ের সময়" } as L10n,
  today: { en: "Today's text", bn: "আজকের পাঠ" } as L10n,
  gone: { en: "This section is no longer in the corpus.", bn: "এই ধারা আর কর্পাসে নেই।" } as L10n,
  notes: { en: "Official amendment notes, verbatim", bn: "সরকারি সংশোধনী টীকা, হুবহু" } as L10n,
  removed: { en: "removed", bn: "বাদ" } as L10n,
  added: { en: "added", bn: "যোগ" } as L10n,
  failed: { en: "The re-check could not run just now. Please try again.", bn: "এখন আবার যাচাই করা গেল না। পরে আবার চেষ্টা করুন।" } as L10n,
};

export type DiffPart = { text: string; kind: "same" | "del" | "add" };

const MAX_TOKENS = 1500; // a section; beyond this the diff falls back to whole-text replace

/** A word diff (longest common subsequence over words and the spaces between them), after NFC. */
export function wordDiff(before: string, after: string): DiffPart[] {
  const a = before.normalize("NFC").split(/(\s+)/).filter(Boolean);
  const b = after.normalize("NFC").split(/(\s+)/).filter(Boolean);
  if (a.length > MAX_TOKENS || b.length > MAX_TOKENS) {
    return before === after ? [{ text: after, kind: "same" }] : [{ text: before, kind: "del" }, { text: after, kind: "add" }];
  }
  const n = a.length, m = b.length;
  const dp = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const out: DiffPart[] = [];
  const push = (text: string, kind: DiffPart["kind"]) => {
    const last = out[out.length - 1];
    if (last && last.kind === kind) last.text += text;
    else out.push({ text, kind });
  };
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) push(a[i++], (j++, "same"));
    else if (dp[i + 1][j] >= dp[i][j + 1]) push(a[i++], "del");
    else push(b[j++], "add");
  }
  while (i < n) push(a[i++], "del");
  while (j < m) push(b[j++], "add");
  return out;
}
