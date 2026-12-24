import type { AnalysisResult } from "@/lib/api";
import type { Lang } from "@/lib/desk/i18n";
import { citeLabel } from "../format";

/** A cited section's name in the reader's language: the backend's bilingual name, else the English label. */
export function citeName(result: AnalysisResult, citationId: string, lang: Lang): string {
  const named = result.citation_names?.[citationId];
  if (named) return named[lang];
  const section = result.ledger.find((v) => v.claim.citation_id === citationId && v.section)?.section;
  return section ? citeLabel(section) : citationId;
}

/** The short name for a narrow cell ("OEMA 2013 · s.31"); older results without it get the full name. */
export function citeShort(result: AnalysisResult, citationId: string, lang: Lang): string {
  return result.citation_short?.[citationId]?.[lang] ?? citeName(result, citationId, lang);
}

export const isBangla = (text: string) => /[ঀ-৿]/.test(text);

export { money } from "../format";
