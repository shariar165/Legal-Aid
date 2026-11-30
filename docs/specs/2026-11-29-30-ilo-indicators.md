# Spec 30: ILO forced-labour indicators (ilo-indicators)

Spec 29 step **7.2** · tags **[API][UI]** · branch `ilo-indicators` off main. No prompt changes, so the LLM cache
keys stay the same and nothing needs a re-warm. Build it after the 8.1 deploy, or before it, since it doesn't
touch the warm.

## Context
A lawyer reading a migrant contract asks one question first: does this add up to forced labour? Today the answer
is spread out. Each risk is checked on its own: passport retention (PB-PASSPORT), recruitment fees (PB-RECRUIT-FEE),
deductions, hours. Nothing puts them on the scale the ILO itself uses. The ILO publishes 11 operational
indicators of forced labour. Labour inspectors, auditors and the EU's Forced Labour Regulation all read cases
against them.

This spec adds a fixed map from our verified risks to those 11 indicators. It is shown as a "৫ / ১১" chip on the
Case Desk and as a tag in the evidence file. It always carries the label **"ILO operational indicators, not law"**.
The verifier, gates and prompts stay as they are. The indicators only put names on risks that already passed.

## Approach

### 1. The indicator list comes from the ILO, not from us
- **Source (decided):** the ILO's 2025 revised edition, *ILO Indicators of Forced Labour 2025*. It keeps the same
  11 indicator names as the 2012 booklet.
  - URL: https://www.ilo.org/sites/default/files/2025-11/ILO%20Indicators%20of%20Forced%20Labour%202025.pdf
  - The PDF goes in `backend/corpus/raw/ILO Indicators of Forced Labour 2025.pdf`. If ilo.org refuses an automated
    fetch (NORMLEX does), the user downloads it, as with Act 150.
  - The output records the URL, the edition (2025) and the date it was retrieved.
- A new function in `corpus/curate_intl.py`, `ilo_indicators()`, cuts each indicator's name and its short
  description out of the PDF between literal markers.
  - It uses the existing marker-or-fail pattern, so a missing marker fails the build loudly.
  - The output is `corpus/processed/ilo_indicators.json`: `{source, url, retrieved_at, indicators: [{id, name_en,
    text_en}]}`. Ids are slugs made by the script (`retention-of-identity-documents`).
- **This file is not part of `corpus.jsonl`.** Retrieval never sees it, so no prompt and no cache key changes. That
  keeps the step [API][UI].
- **Bangla names (decided):** we use our own translation, kept in `web/src/lib/desk/i18n.ts` next to each
  indicator id. It always carries a label saying it is ours, with the note "not an official ILO translation". The
  ILO's English name shows on hover (as the `title` and in the accessible description), so the source name is
  always one step away. In the en UI, only the ILO's English name shows.

### 2. A fixed map, written by people and checked by tests
- `backend/ain/playbook/indicators.yaml` maps a playbook `rule_id` to **exactly one** indicator id. The map is a
  judgment about fit, not law. **Approved by the user (2026-11-30):**

  | rule_id | indicator |
  |---|---|
  | PB-PASSPORT | retention of identity documents |
  | PB-RECRUIT-FEE | debt bondage |
  | PB-DEDUCTION-CAP | debt bondage |
  | PB-PROMISE-GAP | deception |
  | PB-HOURS | excessive overtime |

  - Each risk lights one indicator, never two. A test enforces it (the YAML value is a string, not a list).
  - **Left out on purpose:**
    - PB-PENALTY: Contract Act s.74 damages between companies, not a penalty on the worker for leaving.
    - PB-RETURN-COST and PB-RETURN-TICKET: an unpaid ticket home is not the ILO's restriction of movement.
    - every rule with no forced-labour fit (PB-NONCOMPETE, PB-EXPORT-PROCEEDS, PB-WORKER-DATA, …).
  - Two rules lighting the same indicator (RECRUIT-FEE and DEDUCTION-CAP, both debt bondage) count it once in the
    "n / 11" total. The popover lists both risks under it.
- **Adversary risks are not mapped.** They have no `rule_id`, and their categories (interaction, absence,
  regime_conflict) say nothing about the indicators. The README says so.
- `ain/indicators.py` (new, small) loads the JSON and the map once, the same way `ain/ratification.py` loads
  `ratifications.yaml`.

### 3. The model: computed, so older results have it too
- `ain/models.py`:
  - `IloIndicatorHit {id, name: L10n, risk_ids: list[str], rule_ids: list[str]}`.
  - A computed field `AnalysisResult.ilo_indicators -> IloIndicators {hits: list[IloIndicatorHit], total: int,
    source_url: str, label: L10n, eu_flr: EuFlrNote | None}`.
  - Same pattern as `ratification` and `citation_short`: it imports `ain.indicators` inside the property.
- Only risks with `status` of `confirmed` or `partial` count. A **dropped** risk never lights an indicator,
  because the claim behind it failed a gate.
- `total` is the count of indicators in the JSON. The 11 comes from the ILO source and is never hard-coded.

### 4. The EPZ sample: exposure under the EU Forced Labour Regulation
- When the route includes the `eu_dd` pack (the EPZ / buyer-supply-chain sample), `eu_flr` carries a note: these
  indicators are what an EU importer's due diligence will look for, and the Regulation applies from its date of
  application.
- Two facts are **cut from the official EUR-Lex CELLAR text** of Regulation (EU) 2024/3015 by the same
  `ilo_indicators()` build, never typed: the regulation's number, and the date in its final article. The number is
  checked against the text during the build. The text is downloaded to `corpus/raw/` like the CSDDD file.
- The wording is "exposure", never "violation". The Regulation bans products made with forced labour from the EU
  market, and the worker's contract does not breach it.

### 5. UI
- `web/src/components/counsel/desk/CaseDesk.tsx`: a chip in the desk header, "৫ / ১১" (Bangla digits in bn, ASCII
  in en). Its accessible name is "5 of 11 ILO forced-labour indicators". It opens a small popover with:
  - the list of indicators lit, each linking to the risk rows;
  - the label "ILO operational indicators, not law";
  - the source link;
  - the EU FLR note when present.
- `web/src/components/counsel/desk/EvidenceFile.tsx`: one indicator tag on the evidence for a mapped risk, styled like
  the ratification badge (`shared/RatifyBadge.tsx`). In bn the tag shows our Bangla name with the "our translation,
  not an official ILO translation" note, and the ILO's English name on hover.
- With 0 indicators lit (the control contract), the chip shows "০ / ১১" in a neutral tone. A clean result is still
  a result.
- Citizen view: not in this spec. The chip is a lawyer's tool, and Citizen keeps the summary from 6.1.
- CSS modules only, existing tokens. Contrast is checked with `scripts/check/contrast.py`.

## Files
- New: `backend/ain/indicators.py`, `backend/ain/playbook/indicators.yaml`, `backend/corpus/processed/ilo_indicators.json`
  (built), `backend/corpus/raw/ILO Indicators of Forced Labour 2025.pdf`, `backend/corpus/raw/<EUR-Lex 2024/3015 CELLAR file>`,
  `backend/tests/test_indicators.py`.
- Changed: `backend/corpus/curate_intl.py` (`ilo_indicators()`), `backend/ain/models.py` (computed field + models),
  `web/src/lib/api.ts` (types), `web/src/components/counsel/desk/CaseDesk.tsx` and `EvidenceFile.tsx` (+ their CSS
  modules), `web/src/lib/desk/i18n.ts`, `README.md` ("Honest limitations"), `docs/AI_USAGE.md` (one line: a fixed
  map, no model involved).
- Skill: `rebuild-corpus` is **not** needed, because `corpus.jsonl` doesn't change. Run `curate_intl` only for the
  new file.

## Flag
`indicators.enabled: false` in `ain/config.yaml`. When it is off, the computed field returns `None` and the UI
shows nothing. Turn it on after Gate 3 passes. The map is already approved.

## Tests (Gate 1)
- `test_indicators.py`:
  - every id in `indicators.yaml` exists in `ilo_indicators.json`;
  - every `rule_id` exists in `rules.yaml`;
  - each rule maps to exactly one indicator (a string, not a list);
  - PB-PENALTY, PB-RETURN-COST and PB-RETURN-TICKET are absent from the map;
  - every indicator id has a Bangla name in `web/src/lib/desk/i18n.ts` (the test reads the TS file);
  - the JSON holds exactly the number of indicators the source lists, and no name is empty;
  - each indicator's `text_en` is found verbatim in the text extracted from the raw PDF (the same check the
    playbook-quote test does), so nothing in the JSON was typed by hand.
- The computed field:
  - a result with a confirmed PB-PASSPORT lights retention of identity documents, and nothing else;
  - confirmed PB-RECRUIT-FEE and PB-DEDUCTION-CAP together light debt bondage once, listing both risk ids;
  - the same risk `dropped` lights none;
  - an adversary risk lights none;
  - flag off → `None`;
  - a saved older result (fixture JSON) loads and gets the field.
- The EU FLR note appears only when `eu_flr` is in the route, and its date equals the one cut from the CELLAR file.
- Prompt hashes: `python -m scripts.prompt_hashes --out <branch.json> --against <main.json>` (with `AIN_DENSE=0
  AIN_LEDGER=1`) shows **no change** on any sample. That proves the tag.

## Gates
- Gate 1: `cd backend && python -m pytest -q`.
- Gate 2: not needed, because there is no prompt change (the prompt-hash check above is the proof).
- Gate 3:
  - `npm run lint && npm run build` and `python scripts/check/contrast.py`;
  - `shot.py audit-all --against main` on the Case Desk states, at 390, 820 and 1440 px, light and dark;
  - before/after screenshots in `docs/design/ilo-indicators/`.

## Done when
- The Malaysia text sample and the EPZ sample show the chip with the count the map gives. The EPZ chip carries the
  EU FLR note. The control sample shows "০ / ১১".
- Each lit indicator links to at least one verified or partial risk row.
- The label "ILO operational indicators, not law" is visible in the popover and in each evidence tag's tooltip
  and accessible name.
- 0 axe violations and no target under 24 px on the touched states. No sideways scroll at 390 px.
- No sample's prompt hash changed.

## README "Honest limitations" line
"The ILO indicator chip is a fixed map from our playbook rules to the ILO's 11 operational indicators. It is a
reading aid, not a legal finding, and it does not count risks the Adversary found on its own. The Bangla indicator
names are our translation, not an official ILO translation."

## Decisions (user, 2026-11-30)
1. **The map:** as in the table in §2. Each risk lights one indicator. PB-PENALTY and both return-cost rules are out.
2. **Source:** the ILO's 2025 revised edition (same 11 names), at the URL in §1.
3. **Bangla names:** our own translation, labelled as ours with the "not an official ILO translation" note, and the
   ILO's English name on hover.
