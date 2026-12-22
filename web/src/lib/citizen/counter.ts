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

/** one tick of the count-up: big strides while far from the target, single steps as it lands, so it reads as counting */
export function countStep(current: number, target: number): number {
  const gap = target - current;
  if (gap === 0) return current;
  return current + Math.sign(gap) * Math.max(1, Math.ceil(Math.abs(gap) / 12));
}

/** the creep's time constant: two-thirds of the way to the cap after 30 s */
export const STEP_CREEP_MS = 30_000;

/** how far into the running step to show, from the time spent in it: starts at 0.1, creeps toward 0.9 and never reaches
    the step's end, which only the server's `step` event passes (spec 36, outcome) */
export function stepFraction(elapsedMs: number): number {
  const t = Math.max(0, elapsedMs);
  return 0.1 + 0.8 * (1 - Math.exp(-t / STEP_CREEP_MS));
}
