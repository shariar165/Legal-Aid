/** What each Listen button on a result says (spec 39). The page and the speaking route both ask here. */

import type { CitizenCard, CitizenView } from "@/lib/api";
import type { Lang } from "@/lib/citizen/i18n";
import { toPieces } from "./bangla";

/** A card, line by line: its title, its big figure, its lines. */
export const cardLines = (card: CitizenCard, lang: Lang): string[] =>
  [card.title[lang], card.big?.[lang] ?? "", ...card.lines.map((l) => l[lang])].filter(Boolean);

/** Every sentence of a result that has a Listen button, by key: the speaking route says these and nothing else. */
export function sayable(view: CitizenView): Map<string, string> {
  const all = [...view.cards.flatMap((card) => toPieces(cardLines(card, "bn"))), ...toPieces([view.letter.bn], true)];
  return new Map(all.map((p) => [p.key, p.spoken]));
}
