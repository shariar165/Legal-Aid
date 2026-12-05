import type { Sample, SampleGroup } from "@/lib/api";
import type { IconName } from "@/components/shared/Icons";
import type { L10n } from "@/lib/citizen/i18n";

/** The sample gallery (spec 33 step 0.3): one row per scenario, grouped, in this order. A new sample only adds an
    entry to the backend's SAMPLES. */
export const GROUPS: { id: SampleGroup; name: L10n; icon: IconName }[] = [
  { id: "abroad", name: { bn: "বিদেশের চুক্তি", en: "Contracts abroad" }, icon: "globe" },
  { id: "notice", name: { bn: "নোটিশ", en: "Notices" }, icon: "bell" },
  { id: "factory", name: { bn: "কারখানা", en: "Factory papers" }, icon: "factory" },
  { id: "control", name: { bn: "নির্ভুলতা যাচাই", en: "Precision check" }, icon: "shieldCheck" },
];

/** A scenario: its primary entry first, then the other variants. */
export interface Scenario {
  id: string;
  primary: Sample;
  /** every entry, primary first; length 1 for a scenario without variants */
  entries: Sample[];
}

export function scenarios(samples: Sample[], surface: "citizen" | "counsel"): Scenario[] {
  const by = new Map<string, Sample[]>();
  for (const s of samples) {
    if (!s.surfaces.includes(surface)) continue;
    by.set(s.scenario, [...(by.get(s.scenario) ?? []), s]);
  }
  return [...by].map(([id, entries]) => {
    const primary = entries.find((e) => e.primary) ?? entries[0];
    return { id, primary, entries: [primary, ...entries.filter((e) => e !== primary)] };
  });
}

/** The groups that have at least one scenario, in GROUPS order, each with its scenarios. */
export function grouped(list: Scenario[]) {
  return GROUPS.map((g) => ({ ...g, scenarios: list.filter((s) => s.primary.group === g.id) })).filter((g) => g.scenarios.length);
}
