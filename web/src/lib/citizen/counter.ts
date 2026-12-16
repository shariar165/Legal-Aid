/* The scratched progress counter on the analyzing screen (spec 36). Pure, and free of `@/` imports, so node's test
   runner loads it straight from the source (scripts/check/counter.test.mjs). The digits follow formatNumber in
   ./i18n.ts: Bangla digits through Intl's bn-BD locale. */

export type CounterLang = "bn" | "en";

const fmt = (n: number, lang: CounterLang) => new Intl.NumberFormat(lang === "bn" ? "bn-BD" : "en-US").format(n);

/** the big number: real progress, clamped to 0–100 and rounded, in the screen's digits */
export function counterText(pct: number, lang: CounterLang): { digits: string; sign: string } {
  const n = Number.isFinite(pct) ? Math.min(100, Math.max(0, Math.round(pct))) : 0;
  return { digits: fmt(n, lang), sign: "%" };
}

/** the eyebrow over it: the step running now, 1-based; past the last step it stays on the last */
export function stepText(index: number, total: number, lang: CounterLang): string {
  const i = Math.min(total, Math.max(1, index + 1));
  return lang === "bn" ? `ধাপ ${fmt(i, lang)} / ${fmt(total, lang)}` : `Step ${i} of ${total}`;
}
