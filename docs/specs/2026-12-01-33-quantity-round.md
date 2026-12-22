# Spec 33: Quantity round — more countries, more workers, more documents (work order)

Based on an audit of `main` at cfee141 (2026-11-30). A work order like spec 29: each numbered step is one branch and
one PR. Spec 29 took quality to judge-ready; this round adds coverage without lowering it. The binding constraint is
not coding time but the free model quota, so the round has a **warm calendar** (night warms), not a coding calendar.
If time runs short, stop at the "Must-do line" at the end.

## Deadline 2026-12-15
Set 2026-12-11. It overrides "Suggested order" and the "Must-do line" below.
- **Still in this round:** 1.1, 1.2, 2.1, 3.1, 3.3, 3.5 and Phase 6.
- **Cut:** everything else not already merged: 2.2, 2.3, 2.4, 2.5, 3.2, 3.4, 3.6, 4.1, 4.2 and Phase 5. Phase 0 is
  merged (#43, #44, #45).
- **Warm calendar:** nights 1–4 (1.1, 1.2, 2.1) and night 8 (done). Nights 5 and 6 belong to cut steps. Nights 7, T and
  9 are gone: spec 34.3b's `replay_only` models replay the warmed ERNIE and gpt-oss-120b answers, so `regal-flint`
  needs no night of its own.
- **`rmg_epz`'s 2 replay misses go into the warm on the night of 2026-12-14.**
  - **The keys:** Regal's review on one case, and the Chief Justice ruling that quotes it (spec 34.3b's audit).
  - **Why they miss:** that review was cached on Regal's backup before spec 34.3, gpt-oss-20b. gpt-oss-20b is not added
    to `replay_only`, because it was a backup answer.
  - **Cost:** Regal asks Flint first, so about 1 OpenRouter request. The ruling runs on Groq.

## How to run this with Claude Code
1. Save this file as `docs/specs/2026-12-01-33-quantity-round.md`, add this row to `docs/specs/README.md`, commit on
   main:
   `| 33 | 2026-12-01 | [Quantity round: more countries, more workers, more documents (work order)](2026-12-01-33-quantity-round.md) |`
2. For each step, open Claude Code in the repo root and paste:

   > Read AGENTS.md, CLAUDE.md and docs/specs/2026-12-01-33-quantity-round.md. Do step **N.N** only. Enter plan mode
   > and give me: the files you will change, the tests you will add, every source you will fetch (and any file I must
   > download by hand), which samples' prompt hashes you expect to move, and the checks from the step's "Done when".
   > Wait for my approval. Then build it on the step's branch, run Gate 1 and the step's checks, open a PR, report the
   > results (the prompt-hash report for [PROMPT] steps, before/after screenshots for [UI] steps), and stop.

3. Steps marked **L** are too big for one plan: Claude Code writes their own spec (34, 35, …) in plan mode first,
   using the requirements below as its brief.
4. Tags, as in spec 29: **[UI]** frontend only · **[API]** backend code, no prompt change · **[PROMPT]** changes a
   prompt, the playbook, or corpus text that reaches a prompt, so LLM cache keys change (AGENTS.md rule 8).
   **night** = the step needs a night warm before deploy. Sizes: S (one sitting), M (a day), L (own spec).
5. Order: Phase 0 first. It gives every later step its before/after numbers, and the sample gallery (0.3) that every
   new sample slots into. Then follow "Suggested order" at the end.

## Rules for every step
- AGENTS.md hard rules hold: no hand-typed statute text or section numbers (corpus scripts only), citations only from
  retrieval, the 4 gates and the drafter's stripping untouched, the PII shield on every outbound path, free OpenRouter
  models only, one identical bench verdict prompt, NFC Bangla, no real company in a demo document.
- **Gate 1:** `cd backend && python -m pytest -q` (432 pass on main). **Gate 2** for [PROMPT]: `python -m eval.run_eval`
  (fake) holds the gold set, plus the prompt-hash report
  (`python -m scripts.prompt_hashes --out <branch>.json --against <main>.json`, run with the production flags:
  `AIN_DENSE=0`, and `AIN_LEDGER` as it is set on Railway). **Gate 3** for [UI]: `npm run lint && npm run build`,
  `python scripts/check/contrast.py`, and `shot.py audit-all` on the states the step touches, at 390, 820 and 1440 px,
  light and dark, with before/after screenshots in `docs/design/`. New screens get new audit states.
- **Quantity must not move other samples' prompts by accident** (Q10):
  - Never add a field to `router.FACTS_SYSTEM`. A new fact is read by regex in `ingestion.extract_facts`.
  - A new fact goes into the Adversary's `FACTS:` line only as a suffix written when it is true.
  - A new playbook rule lists only the packs it belongs to, so `Rule.active` keeps it out of every other prompt.
  - The PR's prompt-hash report must move exactly the samples the plan named. If BM25's corpus-wide statistics move
    an unrelated sample, say so and add it to the warm calendar; never "fix" it by changing retrieval.
- **Every legal number in `countries.yaml` carries its verbatim quote** (step 0.2), checked by a test against the
  cited section, like the playbook quotes.
- **A new destination is a package, not a pack:**
  - a registry entry with Bangla name and aliases;
  - corpus sections cut between literal markers;
  - at least 2 playbook anchors (`test_every_country_has_its_own_law_in_the_playbook`);
  - ratification rows for every instrument in the table (C029, C095, C181, P029, ICRMW), read by hand from NORMLEX /
    the UN Treaty Collection as in spec 29 step 2.1;
  - short act names in `ain/naming.py` (`test_every_act_has_a_short_desk_label…`);
  - a help contact with the date checked;
  - a fictional sample with its gallery entry (step 0.3), and a gold entry;
  - `coverage_gaps.yaml` rows for every rule cell left empty.
- **Sources:** official first. A translation is labelled as one ("the Arabic text prevails"). A portal that refuses
  scripts goes in `fetch_intl.MANUAL` with the page to download from. Every record keeps its `retrieved_at`.
- **Fictional samples only:** no real company, agency, licence number or person (AGENTS.md rule 7). Use
  `(fictional)` as the existing samples do.
- **Live calls at night only, one sample per night** (Q13). Use `python -m scripts.warm_clean <id> --keep-backups`.
  Never spend paid credit. Deploy order: Railway, check `/api/health`, then `vercel deploy --prod`.
- Behaviour that is not proven goes behind a flag in `config.yaml`, off by default. Keep README "Honest limitations"
  true, and add a "For judges" row when a step adds a proof a judge can click.
- UI steps never change prompts; prompt steps never restyle.

## Context: the quantity audit

**Method.**
- **Gate 1:** main at cfee141 in a clean venv (`requirements-lite.txt` + pytest, `AIN_DENSE=0`, fake): 432 passed.
- **Counts:** corpus, playbook, registry, samples and gold set were counted by script. Step 0.1 makes that script
  permanent.
- **Market figures:** BMET data as reported in the press (links under "Sources").

**Direction (agreed in chat, 2026-12-01).**
- No new domains this round: no rent, land or NDA. The corpus, playbook and gates are built for labour and migration.
- Quantity grows along the worker's journey instead: more destinations, more kinds of worker (domestic workers), more
  documents (notices, payslips).
- The Rehearsal Council stays shelved. It never ran live, and a live 10-turn rehearsal costs about 20 of the 50 daily
  OpenRouter requests. Its code-only parts may be salvaged (step 5.2).
- Free tiers only.

| Area | On main | What holds it back |
|---|---|---|
| Corpus | 1,163 sections: Bangladesh ~1,105, ILO/UN/EU/standards/companies 23, destinations **35** | SA 4 · AE 5 · MY 7 · QA 4 · OM 5 · KW 3 · SG 3 · BH 4 |
| Rule × destination | **30 of 56** cells (7 country-aware rules × 8 packs) | min wage and hours: Malaysia only; passport: 4 of 8 |
| Registry figures | caps 7 of 8, minimum wage 1, hours 1 | the hours test hard-codes Malaysia's wording |
| Worker types | general workers only | no domestic workers |
| Document types | contract (+ employer policy) | no notice, no payslip |
| Samples / gold | 6 samples (MY×2, SA×2, EPZ, control) / 5 gold docs | 6 of 8 destinations never run end-to-end |
| Sample list | Citizen home: 5 same-weight cards for 3 scenarios; Counsel: a flat grid | every sample this round adds makes it longer |
| Approved, unbuilt | spec 30 (ILO indicators), spec 32 (law alerts) | — |
| Docs | `/docs` and `AI_USAGE.md` say 274 tests, 1,157 sections | main has 432 and 1,163 |

**Findings** (steps cite these ids):
- **Q1 The biggest market has the thinnest pack.**
  - Market: Saudi Arabia took 752,705 of ~1.13 million workers in 2025, over two-thirds, and more than half again in
    Feb–Aug 2026.
  - Corpus: it has 4 articles (a40, a61, a84, a93), all from the WIPO English translation of the 2005 text
    (`sa_labor_wipo`). Each is `status: amended`, so every Saudi citation carries a Gate 4 warning.
  - Royal Decree M/44 amended 38 articles, removed 7 and added 2; the amendments are in force since February 2025.
  - HRSD publishes the Labor Law in English: https://www.hrsd.gov.sa/en/node/5575978.
- **Q2 No domestic workers, and a wrong regime nobody catches.**
  - The law: Saudi Labor Law Art. 7 exempts "domestic workers and those considered as such". They fall under the
    Regulation for Domestic Workers and Those in Similar Positions, which replaced Ministerial Decision 310/1434 and
    has been in force since 21 Sep 2024 (ILO country profile).
  - The code: `router.decide` adds the destination's pack from the country alone (`backend/ain/agents/router.py:56-58`),
    and `DocFacts` has no occupation fact (`models.py:88`). So a housemaid's contract is checked against a law that
    exempts her, and Gate 1 passes it.
  - The same pattern exists elsewhere: the UAE (Federal Decree-Law 9/2022) and Kuwait (Law 68/2015) have separate
    domestic-worker laws.
  - Who it affects: 62,163 women migrated in 2025, 44,832 of them to Saudi Arabia, where most are domestic workers.
- **Q3 Two destinations are missing.**
  - **Maldives** was in the top five in 2025 (~40,000 workers).
    - Law: Employment Act 2/2008; the LRA's consolidated unofficial English translation runs to 21 Sep 2022. An 8th
      amendment was ratified in 2024.
    - Its 2021 Minimum Wage Order sets its rates under a heading for workers *other than expatriate employees*. Unless
      another part covers expatriates, a Maldives minimum-wage cell is a sourced absence, not a gap.
  - **Jordan** is the second destination for women (10,525 in 2025): garment factories and domestic work.
    - Law: Labour Law 8/1996; the Ministry of Labour publishes it in English. Domestic workers come under a regulation
      (Regulation 90/2009).
    - A 2021 summary reports a separate, lower minimum wage for migrant workers with exclusions, and no ban on
      charging recruitment fees. Re-check both against official text.
  - **"Dinar"** is now three currencies (KWD, BHD, JOD). "JD" is also "job description".
- **Q4 Rule × destination: 30 of 56 cells.**

  | Rule | SA | AE | MY | QA | OM | KW | SG | BH |
  |---|---|---|---|---|---|---|---|---|
  | PB-PASSPORT | · | ✓ | ✓ | · | ✓ | · | ✓ | · |
  | PB-RECRUIT-FEE | ✓ | ✓ | ✓ | ✓ | ✓ | · | ✓ | ✓ |
  | PB-MIN-WAGE | · | · | ✓ | · | · | · | · | · |
  | PB-DEDUCTION-CAP | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
  | PB-HOURS | · | · | ✓ | · | · | · | · | · |
  | PB-RETURN-TICKET | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · |
  | PB-END-OF-SERVICE | ✓ | ✓ | · | ✓ | · | ✓ | · | ✓ |

  - Some empty cells are true absences: Saudi Arabia has no statutory minimum wage (ILO country profile). Others are
    sections we never cut. Today nothing tells them apart.
  - `tests/test_countries.py:45` hard-codes Malaysia's wording ("more than eight hours in one day"), so a second
    country cannot get an `hours_limit` without generalising the test. `FIGURE_WORDING` (line 15) knows only 50% and
    25%.
- **Q5 Six of eight packs have never run end-to-end.** AE, QA, OM, KW, SG and BH have no sample and no gold doc. A
  wrong anchor there would first show in front of a user.
- **Q6 The টাকা ledger is built but empty.** Each of these waits for payslips:
  - `LedgerRow.paid` (`models.py:365`)
  - the `paid_vs_paper` mismatch (`models.py:346`)
  - `ClaimLine.basis="accrued"` (`models.py:379`)
  - `ClaimProjection.accrued_total` (`models.py:399`)

  The ledger's own docstring says so (`ledger.py:7`).
- **Q7 No notice input, though the brief asks for one.**
  - The brief's third example is a photo of a notice turned into a filing timeline (spec 29 step 7.7, unbuilt).
  - Bangladesh's side is already in the corpus: the Labour Act and OEMA are scraped whole (368 and 53 sections). The
    destination side is not.
- **Q8 End-of-service is a risk but never a number.** PB-END-OF-SERVICE has anchors for SA, AE, QA, KW and BH. But
  `ledger.claim_projection` (`ledger.py:421`) projects only the minimum-wage shortfall and recruitment deductions.
- **Q9 Specs 30 and 32 are approved and unbuilt.** Spec 32 indexes each saved job's citations. If it is merged before
  step 1.1, the Saudi re-cut becomes a real, detected change on saved Saudi jobs, not a simulated one.
- **Q10 Where quantity moves every prompt:**
  - `router.FACTS_SYSTEM` (`router.py:32-38`) is in every sample's facts call.
  - The Adversary's `FACTS:` line (`adversary.py:407`) is in every Adversary call.
  - BM25 is fitted on the whole corpus (`retrieval.py:40`), so new sections shift term weights for every pack.
  - A rule enters the Adversary prompt only when `Rule.active` (`risk_analyst.py:52`; used at `adversary.py:541`).
- **Q11 No way to share a photo in.**
  - Workers get contract photos in WhatsApp/IMO, but Citizen takes a photo only from its camera or file inputs
    (`HomeScreen.tsx:92-117`). There is no web manifest and no service worker.
  - A share target that POSTs to the server would send the photo off the device, which the hosted path promises
    never happens (spec 28). The service worker must catch the share instead.
- **Q12 Docs drift.** `web/src/app/docs/page.tsx:236` and `docs/AI_USAGE.md` (lines 93, 137, 173) still say 274 tests
  and 1,157 sections.
- **Q13 The warm budget.**
  - OpenRouter's free tier allows 50 requests a day. A Virtual Bench costs 6 OpenRouter calls per high or critical
    risk. In practice that is one sample per night.
  - Each [PROMPT] step must name the samples it moves, and the calendar at the end must hold them.
  - `long_migrant_msa.txt` routes to Saudi Arabia but is eval-only (not in `api.SAMPLES`). It needs a live run only
    for the final live eval.
- **Q14 The sample list does not scale, and already looks cluttered.**
  - Citizen home shows 5 cards (`HomeScreen.tsx:211-232`; the control is filtered out at line 42), but they are only 3
    scenarios. Malaysia photo and Malaysia text are the same contract, and so are Saudi and Saudi + policy.
  - Four of the five cards carry the same file icon. The icon encodes the input format, not what a worker looks for.
  - Titles follow three grammars ("…র চাকরির চুক্তি (ছবি)", "… + …", "… · …"). Subtitles mix the worker type, the
    file format and a question.
  - Counsel (`CounselStart.tsx:227-256`) repeats the same flat list as a grid.
  - This round adds about five samples (steps 1.2, 2.1, 2.2, 4.1): about eleven same-weight cards if nothing changes.

## Phase 0 — measure quantity, and make room for it

### 0.1 Coverage report [API] S · branch `coverage`
**Why:** every step in this round needs the same before/after numbers, like spec 29's 0.1 audit.

**Build:**
- `backend/eval/coverage.py` (`python -m eval.coverage [--out docs/design/audit/coverage-<branch>.md] [--json]`). It
  reports:
  - for each destination:
    - sections per pack;
    - registry figures present (minimum wage, deduction cap, hours, end-of-service);
    - the domestic-worker block (step 1.2);
    - each rule cell: ✓, `n/a` (with reason and source), or `missing`;
    - samples, gold docs and the help contact;
  - for Bangladesh: acts and section counts;
  - totals.
- `backend/corpus/coverage_gaps.yaml`: a fact table of true absences (`country, rule, reason, source, checked`). Seed
  it with SA · PB-MIN-WAGE (no statutory minimum wage; ILO country profile). A test checks that every row's country
  and rule exist and its source is a URL.
- `GET /api/coverage` returns the same JSON, with no job data and no auth.
- Run it on main and commit `docs/design/audit/coverage-baseline.md`.

**Done when:**
- The baseline reproduces Q1–Q5: 35 destination sections, 30 of 56 cells, 6 samples, 5 gold docs.
- Prompt hashes are unchanged on all samples.

**Result (2026-12-03, branch `coverage`).** Baseline: `docs/design/audit/coverage-baseline.md` (+ `.json`), main at
b8b147a.
- **Counts:** 1,163 sections (BD 1,105 · destinations 35 · other 23). Cells: 30 of 56 anchored, 1 `n/a`, 25 missing.
  The matrix matches Q4 cell for cell. 6 samples (MY 2, SA 2, BD 2) and 5 gold docs.
- **Where the code is:** the count lives in `ain/coverage.py`. `eval/coverage.py` is only the CLI, because Railway's
  image ships no `eval/*.py`. `scripts/railway_up.sh` now copies `eval/gold.yaml`, so `/api/coverage` can count the
  gold set live.
- **Seed gap:** SA · PB-MIN-WAGE. The ILO profile (updated December 2023), p. 1 says "MINIMUM WAGE: Not specified by
  law". The same profile names Ministerial Decision 40676/1445 (in force 21 Sep 2024) as the domestic-worker
  regulation that replaces 310/1434, which is useful for step 1.2.
- **Also found:** the report's "Amended" column shows that the AE, QA and KW sections are `status: amended` too, not
  only SA's.
- **Checks:** the prompt hashes of all 6 samples are unchanged, with the ledger both off and on. The fake eval is
  unchanged.

### 0.2 Quotes on every registry figure [API] S · `registry-quotes` · Q4
- **Quotes:** each `min_wage`, `deduction_cap` and `hours_limit` in `countries.yaml` gets a `quote:`, the verbatim
  phrase from its cited section that states the figure.
- **Test:** `test_registry_figures_are_stated_in_the_cited_sections` (`tests/test_countries.py:31-46`) drops
  `FIGURE_WORDING`, `HOURS_WORDS` and the Malaysia phrase. Instead it checks that the quote is in the section text
  (NFC, whitespace-normalised) and that the figure appears in the quote as digits or words.
- **`Country`** (`countries.py:37`) gains `domestic: dict | None = None` and `end_of_service: dict | None = None`,
  unused until steps 1.2 and 3.3.
- **No prompt change:** the calculator reads the same numbers.

**Done when:**
- Every current figure carries a quote.
- A wrong quote or a wrong figure fails the test.
- Prompt hashes are unchanged.

**Result (2026-12-05, branch `registry-quotes`).**
- **Quotes:** 9 quotes on 9 figures: 7 caps, MY's minimum wage, and MY's hours, which has one quote per number. The
  cap and minimum-wage quotes are the playbook's anchor quotes for the same sections; the hours phrases are cut from
  s.60A by script.
- **Why hours carry two quotes:** one quote spanning both numbers would also hold s.60A(1)(c)'s "ten hours", so a
  wrong `day: 10` would pass.
- **The rule for later steps:** a figure with one number has one `quote`; a figure with several numbers has a
  `quote` dict with the same keys. Steps 1.1, 2.3 and 3.3 follow it.
- **How a number is read:** as digits (never inside a longer number), as cardinal words (`number_words`), or for a
  percentage as its fraction. SA states its cap as "half" and OM as "one-fourth".
- **Checks:** 9 mutation cases fail as they should. Prompt hashes are unchanged for all 6 samples, with the ledger
  off and on. Coverage totals are unchanged.

### 0.3 Sample gallery: one section that scales [API][UI] M · `sample-gallery` · Q14
**Why:** the list already looks cluttered with 3 scenarios, and this round adds about five more. Build the structure
before any new sample lands; every later step then only adds an entry.

**API** (`backend/ain/api.py:48`, `GET /api/samples`):
- **New fields** on each `SAMPLES` entry:
  - `group`: `abroad` | `notice` | `factory` | `control`.
  - `scenario`: entries that share it are variants of one row. Today: `migrant_photo` + `migrant_text`, and
    `migrant_sa` + `migrant_sa_policy`.
  - `variant`: `{bn, en}`, the label of its pill (ছবি / লেখা / + কোম্পানির নীতি), plus `primary: true` on the
    variant that a tap on the row itself runs.
  - `country`: the registry code, or `BD`.
  - `who`: `{bn, en}`, e.g. নির্মাণ শ্রমিক, গৃহকর্মী, চাকরি শেষের চিঠি.
  - `shows`: `{bn, en}`, one line on what the sample shows. Write it from its gold expectations, never as a count that
    changes with a warm.
  - `proves`: `{en}`, Counsel's "what it proves" line, e.g. "Regime switch: the EPZ Act replaces the Labour Act".
  - `featured`: exactly one entry (`migrant_photo`), Citizen home's one-tap sample.
  - `new`: a bool for the "নতুন" badge, cleared after final judging.
  - `surfaces`: `["citizen", "counsel"]`. `control` is `["counsel"]`, which replaces the hard-coded filter at
    `HomeScreen.tsx:42`.
- **Titles:** `title` still travels with the sample (the analyzing screen names it, spec 29 step 4.4). Rewrite every
  title to one grammar: `<country or place> · <who or what>`, e.g. "সৌদি আরব · নির্মাণ শ্রমিক",
  "ঢাকা ইপিজেড · নিয়োগপত্র". `subtitle` becomes `shows`.
- **Ids and files stay unchanged.** The warm cache, `comparisons.json`, the tour (`CounselStart.tsx:26`) and README
  links key on them. Titles reach no prompt.
- **Tests:**
  - every entry has the new fields;
  - exactly one `featured`, and exactly one `primary` per scenario;
  - `country` is in the registry or is `BD`;
  - Bangla titles are at most 32 code points. That is only a guard; Gate 3 proves no title wraps at 390 px.

**Citizen** (`web/src/components/citizen/`):
- **Home:** the list (`HomeScreen.tsx:211-232`) becomes a left-aligned label "নমুনা দিয়ে দেখুন" and one grouped
  card with two rows:
  - the featured sample, with a camera icon; one tap runs it;
  - "সব নমুনা দেখুন", with the number of scenarios and the group names as its subline. It opens the samples screen.

  Home's length no longer grows with the number of samples.
- **A new `samples` screen** in `CitizenApp`'s `Screen` union (`CitizenApp.tsx:15`), built as `SamplesScreen.tsx`:
  - **Top bar:** back, which returns home with focus on "সব নমুনা দেখুন", and the language toggle. `useScreenFocus`
    on its heading.
  - **One line under it:** real kinds of paper, invented names and places.
  - **Filter chips:** single-select (`aria-pressed`), each with its count: সব · বিদেশের চুক্তি · নোটিশ · কারখানা.
    A group with no sample gets no chip.
  - **One grouped card per group,** rows separated by hairlines. No boxed card per sample, and no big icon square per
    row: the group header carries the icon.
  - **Rows:** a one-line title, a one-line `shows`, the "নতুন" badge, and for a scenario with variants, small pill
    buttons (ছবি · লেখা · + কোম্পানির নীতি). Nothing interactive nests inside a button: a row with variants is a
    group of buttons; a row without variants is one button.
- **Analyzing screen:** its "try a sample" path (`CitizenApp.tsx:122-125`) opens the samples screen instead of
  scrolling to `#samples-title`.
- **Icons:** add `bell` (notices) and `factory` (factory papers) to `components/shared/Icons.tsx`. `globe` already
  exists for contracts abroad.

**Counsel** (`CounselStart.tsx:227-256`):
- **The flat grid becomes the same groups,** as a table on desktop:
  - columns: Sample (English, with the Bangla title under it) · Law · Input · What it proves · Analyse;
  - below 820 px each row stacks;
  - `control` sits last, in its own group "Precision check".
- **`ProofLine` stays** above the table.

**Optional, decided in plan mode:** `?try=<id>` starts a sample from a link in both modes, so README's "For judges"
rows can link straight to a sample.

**Gates:**
- Gate 1, with the new API tests.
- Gate 3 on the new states: home, the samples screen under each chip, and Counsel start, at 390, 820 and 1440 px,
  light and dark. 0 axe violations, and `contrast.py` passes.
- `/counsel?tour=1` still runs end to end.
- Prompt hashes are unchanged.

**Done when:**
- Home shows two sample rows, however many samples there are.
- Every Citizen sample is on the samples screen, in its group.
- No title wraps at 390 px.
- Counsel shows the grouped table, with the control last.
- The tour is unchanged.

**Result (2026-12-05, branch `sample-gallery`).**
- **API:** the six entries carry the gallery fields; `subtitle` became `shows`, cut to at most 32 Bangla code points
  so it fits one line at 390 px. Titles follow `<place> · <who>`, e.g. "মালয়েশিয়া · মেশিন অপারেটর". No entry is `new`
  (all six shipped before this round). Groups in use: `abroad` (2 scenarios), `factory` (1), `control` (Counsel only).
- **Citizen:** home has the label and two rows: the featured photo sample, and "সব নমুনা দেখুন" (its subline may wrap,
  since it lists the group names). The samples screen has chips for the groups in use; a row with variants is the row
  button plus pill buttons, never nested. Back returns focus to "সব নমুনা দেখুন". The analyzing screen's sample path
  opens the samples screen.
- **Counsel:** one table per group, with fixed column widths so the groups line up, and the control last as
  "Precision check". Rows stack below 820 px.
- **`?try=<id>`** (decided in plan mode): built in both modes. An unknown id leaves the page as it is.
- **Review round (2026-12-06):**
  - The EPZ sample is now "ঢাকা ইপিজেড · কারখানা ও ক্রেতা" / "Dhaka EPZ · factory and EU buyer". Its entry names the
    act it proves (`act: BD-EPZLABOUR-2019`); `/api/samples` turns that into `law` from `naming.SHORT_ACT`, so Counsel's
    Law column reads "EPZ Labour Act 2019" without a hand-typed name.
  - The dark strip under the samples screen in the audit shots was the audit's own `GROW` (`.app{height:auto}` let a
    short screen shrink the frame). The page itself fills the viewport (`.app` 900 px at 390×900); `GROW` now keeps
    `min-height:100dvh`.
  - `eval.run_eval` runs live only with `--live` or `AIN_EVAL_LIVE=1`. Otherwise a live setup runs fake and says so in
    one line, after a bare run spent free quota on 2026-12-05.
- **The audit** now drives samples by `data-sample` id, not by button index (home shows only one sample), and has three
  new states: `citizen-samples`, `citizen-samples-abroad`, `citizen-samples-factory`.
- **Checks:** Gate 1 passes (450). 0 axe violations on every state touched, at 390, 820 and 1440 px, light and dark
  (`docs/design/audit/sample-gallery.md`, against `sample-gallery-before` from main). `contrast.py` passes. Counsel
  start's text under 14 px went down by 6. A headless-Chrome check confirms: home has two rows, every Citizen sample
  sits in its group on the samples screen, and no title or `shows` line wraps or is cut, in bn and en, at all three
  widths. `?tour=1` still runs. Prompt hashes are unchanged for all 6 samples, with the ledger off and on.

## Phase 1 — Saudi Arabia first

### 1.1 Saudi Labor Law: today's text, ~30 articles [PROMPT] M · `sa-labor-current` · Q1 Q4 · night
**Source:**
- **Where:** HRSD's English Labor Law, https://www.hrsd.gov.sa/en/node/5575978 (the Arabic text prevails). If a
  script cannot fetch it, add it to `fetch_intl.MANUAL` and save the page by hand.
- **Is it current?** Before cutting, check the page includes the M/44 amendments: compare one article that law-firm
  summaries list as changed (resignation, probation or maternity leave), and record the result in this spec.
- **If it predates M/44:** keep `status: amended` with a note saying so, and still prefer it to the 2005 WIPO text.

**Build:**
- **`fetch_intl.py` / `curate_intl.py`:**
  - Re-cut a40, a61, a84 and a93 from the HRSD text, **keeping their citation ids**, so rules, gold `must_cite` and
    test fixtures stay valid. The amendment note names M/44.
  - Add about 25 articles chosen for the playbook, the ledger and later steps:
    - scope and exclusions (Art. 7, which step 1.2 needs);
    - the contract and its language;
    - wages paid on time, and deductions;
    - working hours and overtime, weekly rest;
    - annual, sick and maternity leave;
    - notice and termination;
    - end-of-service conditions;
    - travel home;
    - recruitment and transfer costs;
    - the worker's documents, if an article covers them;
    - the time limit for claims (step 4.1).
  - Each article is cut between literal markers. The WIPO file stays in `raw/` for the record.
- **Registry:** SA gets an `hours_limit` with its quote. If the cap article's text changed, re-point and re-quote
  `deduction_cap`.
- **Playbook:**
  - SA anchors for PB-HOURS, and for PB-PASSPORT if the Law or a text we can cut says it.
  - Quotes copied with MCP `get_section`.
  - A cell left empty gets a `coverage_gaps.yaml` row with its reason.
- **Spec 32 interplay:** if step 3.1 is merged first, saved Saudi jobs are flagged "law changed since this check".
  Agree the banner wording in plan mode: the official text is newer, and the law did change in 2025.

**Gates:** Gate 2 (fake) holds the gold set; SA `must_cite` is still met. The prompt-hash report moves `migrant_sa`
and `migrant_sa_policy` (and the eval-only long MSA), nothing else.

**Done when:**
- Coverage shows SA with ≥ 25 sections and 6 of its 7 rule cells filled or `n/a`.
- Saudi citations pass Gate 4 without the 2005 warning (or carry the honest "predates M/44" note).
- Only the named samples' hashes moved. Night warm: calendar nights 1–2.

**Result (2026-12-12, branch `sa-labor-current`).**
- **Source:**
  - HRSD's official English Labor Law, one Part per page: One, Three, Five, Six and Nine (nodes 5575978, 5575987,
    5576001, 5576008, 5576027).
  - **Is it current? Yes, it includes M/44.** Art. 151 reads "(twelve) weeks" of maternity leave (2005: ten). Art. 53
    caps probation at "one hundred and eighty days in all cases". Art. 222 is "(Repealed)".
  - No page names M/44. Each Part page was last edited on 2025/09/07.
- **Corpus:**
  - 29 Saudi sections, `in_force`, so Gate 4 shows no warning. a40, a61, a84 and a93 are re-cut under their old ids,
    and 25 articles are added.
  - The display name is "Saudi Labor Law (as amended 2025)"; the ids stay `SA-LABOR-2005-aN`.
  - Art. 101 is skipped, because the page heads it "Article 10:". Art. 7's list skips (E), left as published.
- **Registry and playbook:**
  - The deduction-cap quote is re-copied (the wording changed). `hours_limit` is added from Art. 98: 8 a day,
    48 a week.
  - The 4 SA anchor quotes are re-copied, and PB-HOURS gets an SA anchor.
  - PB-PASSPORT for SA is a sourced absence: the Law has no passport article, and Art. 64 only makes the employer
    return deposited documents.
  - Coverage: SA has 29 sections and all 7 cells filled or n/a.
- **BM25 pinned.**
  - The first build moved other countries' samples. Fitted on the whole corpus, the 25 new sections shifted avgdl
    (135.0 → 133.7) and every token's IDF.
  - Under Railway's flags (`AIN_LEDGER=1 AIN_DENSE=0`), a replay run found new misses in migrant_photo (2),
    migrant_text (11), control (1) and rmg_epz (1), all starting at the Adversary's grounding search. The fake
    prompt-hash report saw none of them, because fake queries are not the model's.
  - BM25's statistics are now pinned from main's 1,163-section corpus (`bm25_pinned.json`).
  - On main, `scripts.replay_check` gave identical results for all 6 samples with and without the pin: every
    search's ids and scores, every call.
  - On this branch, only migrant_sa (34 misses) and migrant_sa_policy (70) change. rmg_epz keeps only its known Regal
    fallback.
  - AGENTS.md rule 9 says corpus changes are checked this way.
- **Checks:**
  - Gold set (fake) is identical to main, and SA `must_cite` is met.
  - The timing_sim re-pin is unchanged.
  - Railway's variables: `AIN_LLM_MODE` is unset and the keys are set, so a miss there is a live call.
- **Spec 32 banner (approved, for when 3.1 lands):** "The Saudi Labor Law text we cite was updated to HRSD's official
  current text, which includes the 2025 amendments (Royal Decree M/44). This check used the 2005 translation."

### 1.2 Domestic workers: a second regime switch [API][PROMPT] M · `domestic-switch` · Q2 · night
**Source:**
- **Regulation:** HRSD's English PDF of the Regulation for Domestic Workers and Those in Similar Positions,
  https://prod.hrsd.gov.sa/sites/default/files/2024-09/Regulation%20for%20Domestic%20Workers%20and%20Those%20in%20Similar%20Positions.pdf.
  Take the decision number and its date from the PDF itself.
- **Bangla:** HRSD also has Bangla pages on domestic workers' rights, e.g.
  https://www.hrsd.gov.sa/bn/knowledge-centre/articles/64955. It can be linked from the Citizen result as an
  official explainer. It is not corpus text.

**Build:**
- **Corpus:** a new act key (e.g. `SA-DOMESTIC-2024`) in pack `sa_domestic`. Cut articles for:
  - who counts as a domestic worker;
  - the contract;
  - wages and when they are paid;
  - fees the employer may not charge;
  - the worker's passport and residence permit;
  - daily rest and the weekly day off;
  - leave;
  - end-of-service;
  - travel home;
  - complaints.
- **Ingestion:** `DocFacts.is_domestic` and `fact_clauses["domestic"]`, by regex only, with a negation guard like the
  EPZ one (`ingestion.py:333-343`).
  - Occupation words, as candidates to test on fictional lines:
    - English: housemaid / house maid, domestic worker / helper / servant, house driver / private driver, nanny.
    - Bangla: গৃহকর্মী, গৃহপরিচারিকা, হাউজমেইড, খাদেমা.
  - A household employer ("head of household", "the employer's residence") only strengthens a hit; it never makes
    one alone.
- **Registry:** a `domestic:` block on SA:

  ```yaml
  domestic:
    general_law: excluded            # excluded | by_regulation | unknown
    exclusion: {citation_id: SA-LABOR-2005-a7, quote: "<verbatim from Art. 7>"}
    pack: sa_domestic                # null while the domestic law is not in the corpus
    label: {en: "…", bn: "…"}
  ```

  - A test checks the exclusion quote against Art. 7, like 0.2's figures.
  - Countries without a block keep their general pack. When `is_domestic` is true there, the route adds a visible
    note (L10n): "This looks like a domestic-work contract. <country>'s domestic-worker law is not in our corpus yet,
    so findings under its general labour law may not apply."
- **Router** (`router.py:56-58`): when `is_domestic` is true and `general_law: excluded`:
  - append `PackDecision(country.pack, reason="Switched OFF: …<Art. 7 quote>… The Regulation for Domestic Workers
    applies instead.")` to `excluded`, and add `sa_domestic`;
  - put domestic packs in `PACK_LABELS` and in the `labour` set (`router.py:85`).

  Gate 1 then fails any Labor Law citation by itself (`verifier.py:45-49`), with no gate change. The plain-chatbot
  comparison scores such a citation `wrong_regime` (`ablation.py:164`).
- **Prompts:**
  - `FACTS_SYSTEM` stays as it is.
  - The Adversary's `FACTS:` line appends ` domestic=True` only when it is true.
- **Playbook:**
  - Add `sa_domestic` anchors to PB-RECRUIT-FEE, PB-PASSPORT, PB-END-OF-SERVICE and PB-RETURN-TICKET, and to
    PB-DEDUCTION-CAP if the Regulation caps deductions. Quotes come from MCP `get_section`.
  - Optional, decided in plan mode: a rule for the weekly day off and daily rest, `packs: [sa_domestic]`, so it is
    active only on domestic contracts. It needs a regex paper fact for rest days; leave it out of v1 if that is
    shaky.
- **Tests:**
  - Update `tests/test_countries.py:55` (`known` includes domestic packs).
  - The switch excludes `sa_labour` with Art. 7's quote.
  - A forced SA-LABOR citation on a domestic doc fails Gate 1.
  - A Saudi construction contract routes exactly as before.
  - The detector misses "not a domestic worker" and ordinary contracts that mention a "family allowance".
- **Sample:**
  - `migrant_sa_domestic.txt`: a fictional housemaid contract in English with a Bangla line. It holds:
    - the passport kept by the sponsor;
    - no weekly day off;
    - recruitment costs deducted from wages;
    - end-of-service waived;
    - a ban on complaining.
  - An entry in `api.SAMPLES` with its gallery fields (step 0.3): group `abroad`, `new: true`, and `proves` "Regime
    switch: Labor Law Art. 7 → the Domestic Workers Regulation".
  - A gold entry with `must_not_cite_prefix: [SA-LABOR-]` and `must_cite` the Regulation's articles.
  - Fake hypotheses in `adversary._fake_hypotheses` (`adversary.py:163`), keyed on domestic patterns, so
    `min_adversary` holds offline.
- **UI:**
  - Check that the route strip shows the switched-off Labor Law with its reason in Counsel and Citizen, as EPZ does.
  - Bangla copy for the reason: Saudi law says "অনুচ্ছেদ", not "ধারা".

**Gates:** Gate 2. The prompt-hash report moves only the new sample; none of the existing six.

**Done when:**
- The housemaid sample routes `sa_domestic`, with Saudi Labor Law switched off citing Art. 7.
- Its memo has no SA-LABOR citation, and at least 3 risks are verified under the Regulation.
- The comparison shows the plain chatbot's Labor Law citations as wrong regime.
- The six existing samples' hashes are unchanged. Night warm: calendar night 3.

**Result (2026-12-18, branch `domestic-switch`).**
- **Source:** HRSD's English PDF, downloaded 2026-12-13. The spec's `prod.hrsd.gov.sa` host does not resolve;
  `www.hrsd.gov.sa` serves the same path. The PDF states no decision number or date, so the act name carries none and the
  note says so. 23 articles in pack `sa_domestic`; the corpus goes from 1,188 to 1,211 sections.
- **Route:** the housemaid sample routes `sa_domestic` and switches `sa_labour` off with Art. 7's quote. A Labor Law citation
  fails Gate 1 by itself. A country without a domestic law in the corpus keeps its pack and shows the note.
- **Rules:** anchors on PB-PASSPORT, PB-RECRUIT-FEE, PB-DEDUCTION-CAP (a quarter, Art. 20), PB-HOURS (ten hours, Art. 10),
  PB-RETURN-TICKET, PB-END-OF-SERVICE and PB-NO-FORUM, and a new PB-WEEKLY-REST for this pack only (a clause regex, no new
  fact). PB-RETURN-COST steps aside for `sa_domestic`, as it does for `sa_labour`.
- **BM25 pin:** 145 tokens appended at their value on main before the pack came in; no existing entry changed.
- **Gate 1:** 557 passed. **Gate 2** (fake): the other five gold documents are as on main; the new one has 100% recall, 91%
  precision, 100% citation validity, with the ledger off and on 3 and 2 off-playbook risks.
- **Prompt hashes and replay check:** the six existing samples are unchanged, ledger off and on. Only `migrant_sa_domestic`
  is new: it needs night 3's warm.
- **Gate 3:** 8 states at 390, 820 and 1440 px, light and dark (`docs/design/audit/domestic-switch.md`). The one axe
  violation (Case Desk "Non-obvious" note, light theme) is on main too. Reading the screens found two false lines, now
  fixed: Counsel's sample table and Citizen's country card both named the Labor Law for the housemaid.
- **Not shown in fake mode:** the plain chatbot's Labor Law citations as wrong regime. The offline chatbot answer is a fixed
  list without Saudi law; the live warm will show what it really cites.

## Phase 2 — more destinations

### 2.1 Maldives [PROMPT] M · `country-mv` · Q3 · night
**Sources:**
- **The Act:** the LRA's consolidated English translation of the Employment Act 2/2008,
  https://lra.gov.mv/employment-act-2-2008-english (as of 21 Sep 2022). Later amendments (8th, 2024) mean
  `status: amended` with a note, unless a newer consolidation is found.
- **Minimum wage:** the Minimum Wage Order (8 Nov 2021),
  https://trade.gov.mv/wp-content/uploads/2023/05/minimum-wage-order-en-v01.pdf. Its rates sit under a heading for
  workers other than expatriate employees. Read the whole order: if no part covers expatriates, record the absence in
  `coverage_gaps.yaml` with the order as source and give MV no `min_wage`.

**Build:**
- **Registry:** code `MV`, name `{en: Maldives, bn: মালদ্বীপ}`, pack `mv_employment`, currency `MVR`.
  - Aliases: maldives, malé/male, hulhumalé, মালদ্বীপ, মালে.
  - Currency aliases: `mvr`, `rufiyaa`. Add "Rf" only if `MONEY`'s lookarounds (`ingestion.py:271`) keep it from
    matching inside words; add a test.
- **Corpus:** cut the sections on:
  - scope;
  - the contract;
  - wages paid on time, and deductions;
  - hours and rest;
  - leave;
  - notice and termination;
  - forced labour;
  - foreign employees' documents and recruitment, if the Act covers them.
- **The rest of the package** (Rules for every step):
  - playbook anchors;
  - ratification rows for all 5 instruments;
  - short names;
  - help contact: Labour Wing, Bangladesh High Commission in Malé (confirm on the mission's site and record the date).
- **Sample:** `migrant_mv_contract.txt`, a fictional resort or construction contract, with its gallery entry (step
  0.3), a gold entry and fake hypotheses.

**Done when:**
- Coverage shows MV with ≥ 8 sections and ≥ 3 filled cells.
- Country detection works in English and Bangla.
- The sample's risks are verified on MV law.
- Only the new sample's hash moved, plus any IDF shift the report names. Night warm: night 4.

**Result (2026-12-18, branch `country-mv`).**
- **Source:** the LRA's translation, consolidated to 21 September 2022, is still the newest official English text. The
  spec knew of the Eighth Amendment (1 September 2024, employing foreigners); there is also a **Ninth** (March 2026,
  termination procedures and quota fees), per the President's Office (Press/Article/31469 and /36329). All 29 sections
  are `amended` with a note naming both, and the five on termination and the one on foreigners' complaints say to check the
  current rule. s.65 and 65-1 (permits and quotas) were left out. The corpus goes from 1,211 to 1,240 sections.
- **Minimum wage:** the whole order was read. It covers only "workers other than expatriate employees", so MV has no
  `min_wage`, with the order as the source in `coverage_gaps.yaml`.
- **Aliases, changed from the plan:** a bare "male" matches "Sex: Male" and a bare "মালে" begins মালেক, a common name.
  The registry uses malé, male', male city, hulhumalé, মালে শহর and হুলহুমালে. "Rf" is in: a test shows it never matches
  inside a word.
- **Figures:** 48 hours a week with no daily limit (s.33 leaves it to regulations), so the hours check now allows a missing
  daily figure. The cap is one third (s.55(b)(2)); it covers lodging, goods, loans and advances, and the proposition says so.
- **Cells:** 3 of 7 country rules anchored (recruitment fee, deduction cap, hours), plus PB-NO-FORUM (s.66); the other 4 are
  sourced absences. No cell is missing.
- **Ratifications** read on 2026-12-18 (NORMLEX in a browser, UN Treaty Collection): C029 on 4 January 2013; not C095, C181,
  P029 or ICRMW. The labour wing in Malé is no. 23 in the Wage Earners' Welfare Board's list; the mission's own site could
  not be reached.
- **Statute splitter:** this Act letters its sub-sections and numbers its list items, the reverse of the others. `bench.units`
  now reads both. It is used only for sections over 8,000 characters or behind the `statute_window` flag (off).
- **Gate 1:** 601 passed. **Gate 2** (fake): the new document has 100% recall, 100% and 90% precision (ledger off, on), 100%
  citation validity and 3 off-playbook risks; the others are as on main.
- **Prompt hashes and replay check:** the seven existing samples are unchanged, ledger off and on. `migrant_mv` is new: 79
  replay misses until night 4.
- **Gate 3:** 10 states at 390, 820 and 1440 px, light and dark, 0 axe violations (`docs/design/audit/country-mv.md`).
  Reading the screens found one misleading line from spec 32: "text as of <date>" gave the day we fetched a law, not the
  day its text stops. It now reads "text fetched <date>".
- **Cap scope (2026-12-18, owner's decision, branch `mv-cap-scope`):** only the deductions s.55(b)(2) names count towards
  the one-third cap. `deduction_cap.covers` in the registry holds each kind with its verbatim quote and the words that find it.
  With no such deduction there is no cap finding. On the sample: lodging 1,400 + food 800 = 36.7%, not 51.7%. Food counts as
  goods ("merchandise sold to an employee"), which is our reading. Kuwait, Oman and the others still count the total.

### 2.2 Jordan [PROMPT] M · `country-jo` · Q3 · night
**Sources:**
- **The Law:** Ministry of Labour English PDF of Labour Law 8/1996,
  https://www.mol.gov.jo/ebv4.0/root_storage/en/eb_list_page/labor_law_no_8_of_1996.pdf. Label it as the ministry's
  translation; the Arabic text prevails. WIPO Lex lists the Arabic as amended up to Law 14 of 2019: check for later
  amendments.
- **Domestic workers:** under Regulation 90/2009. In v1, JO gets `domestic: {general_law: by_regulation, pack: null}`,
  so a Jordanian domestic contract gets 1.2's note; the Regulation itself is step 2.5.
- **Minimum wage for migrant workers:** take the figure only from an official decision text; otherwise it is a sourced
  gap.
- **Recruitment fees:** if no Jordanian text bans charging workers, the JO cell is `n/a` with its source.
  PB-RECRUIT-FEE then rests on P029 Art. 2(d) where Jordan is bound (per the ratification table) and on the voluntary
  standards. Never on a ban we assume.

**Build:**
- **Registry:** code `JO`, `{en: Jordan, bn: জর্ডান}`, pack `jo_labour`, aliases including Amman and আম্মান, currency
  `JOD`.
  - Currency aliases: `jod`, `jordanian dinar`.
  - **No bare `dinar` and no `jd`.** A test proves "JD: Sewing operator" is not money, and that "KD 75" still reads
    as Kuwaiti dinars.
- **Corpus:** scope (Art. 3), the contract, wages and deductions, hours and overtime, weekly rest, leave, notice and
  end-of-service, forced labour and documents if covered, complaints.
- **The rest of the package**, as in 2.1. Help contact: Labour Wing, Bangladesh Embassy in Amman.
- **Sample:** `migrant_jo_garment.txt`, a fictional garment-factory contract for a woman worker. It holds:
  - a dormitory;
  - the passport "for safekeeping";
  - food and housing deductions;
  - a six-day week with overtime "as required".

  With its gallery entry (step 0.3), a gold entry and fake hypotheses.

**Done when:** as 2.1. Night warm: night 5.

### 2.3 Fill the empty cells [PROMPT] M · `fill-cells` · Q4
- **Scope:** for AE, QA, OM, KW, SG and BH (and MV, JO as they land), fill:
  - `hours_limit` + a PB-HOURS anchor where the law states a limit;
  - PB-PASSPORT where an official text exists (QA, KW, BH have none in their packs);
  - a minimum wage where an official English text exists (README: none yet for Qatar or Kuwait).
- **Every cell still empty gets a `coverage_gaps.yaml` row** with a reason and a source.
- **Re-source the amended packs (found by step 0.1's report).** Every AE (5), QA (4) and KW (3) section is
  `status: amended`, so Gate 4 warns on each of their citations, as it did for SA (Q1). Today's sources:
  - **AE:** a FAOLEX copy of MOHRE's 2021 English text, later amended by FDL 14/2022 and 20/2023.
  - **QA:** the Qatari Embassy's 2004 translation (an alkarama.org copy), amended since, e.g. by Law 18/2020.
  - **KW:** the Hungarian Embassy's unofficial translation (archived), amended since, e.g. Articles 51 and 70 in
    2017–2018.

  For each country, look for current official text first: the UAE's legislation portal (uaelegislation.gov.ae) and
  Qatar's Al Meezan. Kuwait may have no official English text.
  - **Where current text exists:** re-cut it between literal markers, **keeping the citation ids**, as step 1.1
    does. Name the amending laws in `amendment_notes`, and set `status: in_force` only if the text includes the
    known amendments. If an anchored quote's wording changed, re-quote it with MCP `get_section`.
  - **Where it does not:** keep `status: amended` and its warning. The coverage report then says so for that
    country: it lists every section still `amended`, with its `amendment_notes`, under its own heading, so the
    warning is visible in the report and not only in the "Amended" count.
- **Warm cost:** none of the live samples routes to these packs, so only IDF shifts can move a hash, from new
  sections and re-cut text alike. The report says which, and the spare nights cover them.

**Done when:**
- Coverage shows no `missing` cell, only ✓ or a sourced `n/a`.
- `test_registry_figures…` passes with the new figures.
- No AE, QA or KW section is `amended` without the coverage report naming it and its note.

### 2.4 A gold contract for every destination [API] M · `gold-all` · Q5
- **Contracts:** one short fictional contract for each country without one (AE, QA, OM, KW, SG, BH) in
  `backend/demo/docs/gold/`. Keep them out of `api.SAMPLES`: they are never warmed and never on the site.
  `run_eval` joins `DEMO_DIR/docs/<name>`; check that `gold/<file>` works, and adjust it if not.
- **Gold entries:**
  - `expect` the rules of that country's filled cells;
  - `must_cite` its own sections;
  - `must_not_cite_prefix` the other countries;
  - no `min_adversary`, so no new fake hypotheses are needed.

**Done when:**
- The gold set holds ≥ 14 documents, and every destination is in it.
- The fake eval reports each one.
- Zero OpenRouter calls.

### 2.5 (upside) UAE and Kuwait domestic-worker packs [PROMPT] M · `domestic-ae-kw`
- **Sources:**
  - UAE: Federal Decree-Law 9/2022 (https://uaelegislation.gov.ae/en/legislations/1593/download), as amended by
    Federal Decree-Law 21/2023.
  - Kuwait: Law 68/2015; find an official or embassy English text, else `MANUAL`.
- **Pattern:** as step 1.2, with each general law's own scope article as the exclusion quote. Then Jordan's
  Regulation 90/2009 if time allows.

## Phase 3 — features with no model calls

### 3.1 Law-change alerts [API][UI] · `law-alerts` · Q9
Build spec 32 as written, before step 1.1 merges if possible.

### 3.2 ILO forced-labour indicators [API][UI] · `ilo-indicators` · Q9
Build spec 30 as written. If step 1.2 added a rest rule, its indicator mapping is a decision for the user, not the
model: the map stays human-written.

### 3.3 End-of-service on the money strip [API][UI] M · `eos-projection` · Q8
- **Registry:** `end_of_service:` for each country with a PB-END-OF-SERVICE anchor, plus SA domestic after 1.2.
  - Formula steps: `{from_year, to_year, amount per year (days or months of wage), wage basis}`, each with
    `citation_id` and a verbatim `quote`, checked like 0.2.
  - A condition the text sets (a minimum service, resignation versus termination) is encoded only if it is quoted.
    Otherwise the line is not drawn.
- **`ledger.claim_projection`** (`ledger.py:421`) adds the projected line "End-of-service the contract takes away"
  only when all three hold:
  - PB-END-OF-SERVICE's claim on that citation is verified (`_verified_claim`, as for the minimum wage);
  - the term is known;
  - the paper wage exists.

  Basis `projected`, label `CLAIM_LABEL`.
- **UI:** the Case Desk money strip and Citizen's hero details show the line with its arithmetic, in Bangla too.
- **No prompt change:** the ledger is code.

**Done when:**
- The Saudi sample shows the line with its arithmetic and citation.
- A dropped claim shows no line.
- Each formula has a test.
- Prompt hashes are unchanged.

### 3.4 Payslips: the টাকা ledger [API][UI] L → its own spec · `payslips` · Q6
Brief for the spec:
- **Input:** per month: gross, each deduction, net, currency, month.
  - Typed, or read on the phone from a payslip photo with tesseract.js (the spec 28 path).
  - Only numbers leave the device, never the image or a name. A confirm card works like the salary check.
- **API:** `POST /api/jobs/{id}/payslips`, like `/promises` and `/term`: no model call, the ledger is recomputed.
- **Ledger:**
  - `paid` cells for salary, deductions and take-home;
  - `paid_vs_paper` mismatches;
  - `accrued` lines over the months actually worked. A shortfall counts only if PB-MIN-WAGE is verified; over-cap
    deductions only if PB-DEDUCTION-CAP is verified.
  - `accrued_total`.
- **UI:** the Case Desk shows the Paid column only once a payslip exists (spec 29 step 3.2 already hides it).
  Citizen gets "বেতনের স্লিপ যোগ করুন" after the result.
- **Flag and README:** behind `ledger.payslips`. The README's "Payslips: not added yet" limitation is rewritten.

**Done when:**
- On the Malaysia sample with two fictional payslips, the desk shows Paid, one `paid_vs_paper` mismatch and labelled
  accrued lines.
- Prompt hashes are unchanged.

### 3.5 Coverage on /docs, and no more hand-typed counts [UI][API] S · `docs-coverage` · Q12
- **`/docs` gets a "Coverage" section** from `GET /api/coverage`:
  - the countries × rules matrix (✓ / `n/a` with the source on hover / missing);
  - sections per country;
  - samples and gold docs per country.
- **No hand-typed counts:** the test and section counts on `/docs` (`page.tsx:236`) come from the live system.
  `AI_USAGE.md` gets today's numbers with an "as of" date.

**Done when:**
- The matrix renders at 390, 820 and 1440 px with 0 axe violations.
- No stale count is left on `/docs` or in `AI_USAGE.md`.

### 3.6 Share to যুক্তি (PWA share target) [UI] M · `share-target` · Q11
- **Manifest:** `web/src/app/manifest.ts`. Read `web/node_modules/next/dist/docs/` first (AGENTS.md).
  - Name যুক্তি, plus icons.
  - `share_target`: POST `multipart/form-data` to `/share`, files `image/*` and `application/pdf`.
- **Service worker:** `web/public/sw.js` catches the POST to `/share`, keeps the file in Cache Storage or IndexedDB,
  and redirects to `/?shared=1`. The file never reaches the server. Nothing else is cached this round. `web/public/`
  is new in git: only `public/ocr/` is ignored (`web/.gitignore:17`).
- **Citizen:** on `?shared=1`, read the kept file and run the normal photo flow (browser OCR when `/api/health` says
  `"ocr": false`).
- **Headers:** `next.config.ts`'s security headers stay; check the worker registers under them.
- **Honest limitation:** Android Chrome only (iOS Safari has no share target).

**Done when:**
- On an Android phone, Share → যুক্তি from WhatsApp opens the salary check for that photo.
- The network log shows no upload of the image.
- The audit on `/` is unchanged.

## Phase 4 — notice mode (the brief's third example)

### 4.1 A notice becomes a timeline [PROMPT][API][UI] L → its own spec · `notice-mode` · Q7 · night
Brief for the spec (spec 29 step 7.7, made concrete):
- **Entry:**
  - An explicit choice: "নোটিশ পেয়েছেন?" on Citizen home and on Counsel start.
  - It is sent as `doc_kind=notice` on `POST /api/analyze`.
  - No classifier and no change to `FACTS_SYSTEM`, so contract runs keep their prompt hashes.
- **Ingestion:**
  - Read the issuer, the notice type and every date. Types: termination, dismissal, absence or "absconding" report,
    wage stoppage, labour-court summons.
  - Regex first (English, Bangla digits, Bangla and English month names). The `fast` model fills only what the regex
    missed, with a prompt that exists only on this path.
- **Rules:** `backend/ain/playbook/notices.yaml` maps notice type × regime to candidate time-limit sections, each with
  a verbatim quote copied with MCP `get_section`.
  - Bangladesh first: the Labour Act and OEMA are already whole in the corpus.
  - Saudi Arabia from steps 1.1 and 1.2.
- **Verification:**
  - Each deadline is a claim through Gates 1–4 with the single judge (Groq), never the Virtual Bench. Notices cost no
    OpenRouter quota.
  - A deadline is shown only if its claim passed. Otherwise the line reads "deadline not in our verified law: ask the
    labour wing". Never a guess.
  - Dates are computed in code from the notice date.
- **Output:**
  - Citizen: the timeline (Bangla first), an `.ics` file built in the browser, the helpline (spec 29 step 1.5) and
    the country's labour wing.
  - Counsel: the timeline, with its claims in Checks.
- **Samples, each with a gold entry and a gallery entry (group `notice`, step 0.3):**
  - a fictional Bangla termination letter from a non-EPZ Gazipur garment factory, as a photo with a pre-cached OCR
    result (`scripts/make_photo_sample.py`, like the Malaysia photo);
  - a fictional Saudi absence or termination notice in English.
- **Flag:** `notice.enabled`, off by default.

**Done when:**
- Both samples show a verified timeline.
- A notice type with no verified deadline shows the honest line and no number.
- Contract samples' hashes are unchanged.
- Gate 3 passes on the new states. Night warm: night 6.

### 4.2 Complaint file [UI][API] M · `complaint-file`
- **One tap from the Citizen result** bundles:
  - the letter;
  - the memo summary;
  - the verified sections, verbatim with links;
  - the told values;
  - for a notice, the timeline.

  Redaction stays the same as the letter's today.
- **Output:** a print-styled page (browser print → PDF, because the Railway lite image has no PDF renderer) plus the
  DOCX from `ain/export.py`.
- **Addressees:** BMET, the labour wing and Probash Bandhu are named as text. Jukti sends nothing anywhere.

**Done when:**
- One tap opens the bundle.
- The print preview fits A4.
- 0 axe violations.

## Phase 5 — upside (only after the must-do line)
- **5.1** Step 2.5 (UAE and Kuwait domestic packs).
- **5.2 Before-you-pay card** (code only), from the shelved rehearsal:
  - the `ask` lines of `rubric.yaml`;
  - the claims in `promise_checks.yaml` (`git show archive/rehearsal:backend/ain/rehearsal/…`), verified once at warm
    through the gates and replayed after;
  - shown on Citizen home as "টাকা দেওয়ার আগে".
- **5.3 Final-settlement calculator** for Labour Act workers outside EPZs:
  - formula parameters with quotes, as in 3.3;
  - plan mode first lists each separation type's sections and conditions;
  - any type whose conditions can't be encoded from verbatim text is left out.
- **5.4 Case law** (spec 29 step 7.1): Chowdury and Others v. Greece. The case concerned Bangladeshi farm workers and
  forced labour.
- **5.5 Redline** (spec 29 step 7.4).

## Phase 6 — ship and the judge path
- **6.1 Night warms:** the calendar below. Then deploy: Railway, check `/api/health`, then Vercel.
- **6.2 Gallery check [UI] S:** with every new sample in, re-run 0.3's audit states, confirm the featured sample, and
  keep or clear the "নতুন" badges. The `?tour=1` tour is unchanged.
- **6.3 README, AI_USAGE.md, /docs:**
  - new numbers;
  - "Honest limitations" true for every step that shipped;
  - new "For judges" rows:
    - **A second regime switch:** the Saudi housemaid sample. The Router strikes out the Saudi Labor Law (Art. 7),
      and the comparison shows the plain chatbot citing the wrong regime.
    - **A notice photo becomes a timeline.**
    - **Coverage:** `/docs#coverage`.
- **6.4 Final audit:**
  - `eval.coverage` against the baseline, committed as `coverage-after.md`;
  - `audit-all` including the new states;
  - a live check at 390 and 1440 px (`docs/design/live-*.png`).

**Result (2026-12-22, branches `phase6-gallery` and `phase6-docs`).**
- **6.1:** `migrant_sa_domestic` warmed (11 misses → 0; 35 labelled backup answers; OpenRouter 50 → 42 before its last pass).
  `migrant_mv` is **not warm** (79 misses). Deployed once, from `phase6-gallery`: Railway `1b354e84`, then Vercel. Live as a
  guest: `rmg_epz` 58 of 58 calls and `migrant_sa_domestic` 120 of 120 from the cache.
- **6.2:** `migrant_mv` is hidden from both galleries until its warm (`surfaces: []`). Only the housemaid keeps the badge.
- **6.3:** two "For judges" rows, the housemaid and `/docs#coverage`. The plain chatbot's 4 checkable citations on the
  housemaid's contract are all the wrong regime (Labor Law Arts. 84, 84 and 92; Bangladesh Labour Act s.13). The notice row
  is left out, as step 4.1 was cut.
- **6.4:** coverage 30 of 56 cells → 35 of 72, 1,163 → 1,240 sections (`coverage-after.md`). `audit-all`: 132 pages, every
  state, 0 axe violations, against `eos-projection`, the last full audit (`phase6-final.md`). It ran in three parts, merged.
  Live screenshots: `docs/design/live-*.png`. PR #48 was closed: its live run (2026-12-07) is older than the offline run
  `/docs` shows, so `/docs` still has no live eval of the current build.

## Warm calendar (the binding constraint)
One sample per night, after `smoke_live` shows enough quota. Fill in the dates when the steps merge.

| Night | After step | Warm | Notes |
|---|---|---|---|
| 1 | 1.1 | `migrant_sa` | with its comparison |
| 2 | 1.1 | `migrant_sa_policy` | |
| 3 | 1.2 | `migrant_sa_domestic` | new sample + comparison |
| 4 | 2.1 | `migrant_mv` | new sample |
| 5 | 2.2 | `migrant_jo` | new sample |
| 6 | 4.1 | both notice samples | single judge (Groq) only, so both fit one night |
| 8 | — | `migrant_photo` | featured sample: warm every key before a deploy. **Done 2026-12-06:** 106 of 106 calls replay (ledger=1, dense=0); 18 Remedies (Sunny) answers are labelled Groq backups (gemma 429); OpenRouter 50 → 24 |

Replay-miss audit, 2026-12-06 (Railway's flags: `AIN_LEDGER=1`, `AIN_DENSE=0`): `migrant_sa` misses 5 calls and
`migrant_sa_policy` 49 (its Adversary chain was never warmed). Nights 1–2 warm both after 1.1, which moves every Saudi
key anyway. `migrant_text`, `rmg_epz` and `control` miss none.

**Regal → Flint v1.1 (branch `regal-flint`, 2026-12-07).** OpenRouter made ERNIE paid-only and withdrew Flint v1.0, so
Regal moves to Flint v1.1 and every Flint v1.0 backup to v1.1. A model is part of the cache key, and each judge's peer
review quotes the others' opinions, so every bench case moves 5 keys: Regal's opinion and review, Sunny's and Grey's
reviews, the Chief Justice (the memo too if a verdict changes). Per sample: `migrant_photo` 50, `migrant_text` 50,
`migrant_sa` 45, `migrant_sa_policy` 65, `rmg_epz` 25, `control` 0. Nights 1–2 warm the Saudi samples with the new
routing (1.1 moves them anyway), and nights 3–6 warm new samples with it. After each warm, `warm_clean --dry` must list
no Regal (`bench_b`) answer as a fallback.

**Spec 34.3 on the same branch (2026-12-11): Sunny's backup → gpt-oss-20b, Regal's → gpt-oss-120b, `overlap_verify` on.**
No prompt hash moves (all 6 samples, ledger off and on). The backup swap moves 30 more keys, all Groq: Sunny's opinions
that are cached today as gpt-oss-120b backups (Gemma 429s) fall out of Sunny's chain, plus `rmg_epz`'s memo. Per sample
`migrant_photo` +8, `migrant_text` +6, `migrant_sa` +7, `migrant_sa_policy` +5, `rmg_epz` +4, `control` 0, so the
replay-miss audit (`AIN_LEDGER=1`, `AIN_DENSE=0`) counts 59 / 57 / 53 / 89 / 29 / 0, 287 in all. Each re-warm asks Gemma
first; its 429s cost no quota, and 34.2's cool-down holds it to one request per 10 minutes, so the nights' OpenRouter
counts do not change.

**Spec 34.3b (2026-12-11): no nights for `regal-flint`.** Nights 7, T and 9 are dropped. Regal lists ERNIE and Sunny
lists gpt-oss-120b as `replay_only`: their warmed answers replay, labelled "recorded", and are never called again. The
replay-miss audit (`AIN_LEDGER=1`, `AIN_DENSE=0`) is in spec 34's 34.3b section.

**Code freeze:** three days before final judging. No [PROMPT] merge after the last free night.

## Suggested order (about three weeks)
- **Week 1:**
  - 0.1, 0.2, then 0.3 (before any new sample lands);
  - 3.1 (so 1.1 is a real alert), then 1.1 → nights 1–2;
  - 1.2 → night 3.
- **Week 2:**
  - 2.1 → night 4, and 2.2 → night 5;
  - 2.3 and 2.4;
  - 3.2, 3.3 and 3.5.
- **Week 3:**
  - 4.1 (its spec first) → night 6;
  - 4.2;
  - upside if time allows;
  - Phase 6, then freeze.

## Must-do line
If time runs short, do 0.1, 0.2, 0.3, 1.1, 1.2, 2.1, 2.2, 2.3, 2.4, 3.1, 3.3, 3.5, 4.1 and Phase 6. The rest is upside:
3.2, 3.4, 3.6, 4.2 and Phase 5.

## Out of scope this round
- New domains: rent, land, NDA, commercial review.
- WhatsApp or Messenger bots.
- Voice input: audio leaving the device breaks AGENTS.md rule 3.
- A live Rehearsal Council, and new council features.
- Other origin countries (Nepal, India, Sri Lanka).
- Fine-tuning, local LLMs, and any paid credit.

## Sources (checked 2026-12-01)
- **BMET via the press:**
  - Saudi share 2025: [Bangladesh Monitor](https://bangladeshmonitor.com.bd/en/around-113-million-bangladeshis-fly-abroad-for-jobs-in-2025)
  - Top five incl. Maldives: [TBS](https://www.tbsnews.net/bangladesh/migration/overseas-employment-1127-2025-boosting-remittances-reserves-1323731)
  - Women, Saudi and Jordan: RMMRU report via [The Financial Express](https://thefinancialexpress.com.bd/national/bangladeshs-overseas-labour-migration-up-12pc-in-2025-rmmru) and [UNB](https://unb.com.bd/news/tag/148045)
  - Domestic work: [Prothom Alo](https://en.prothomalo.com/bangladesh/a270c8evi8)
  - 2026 concentration, Malaysia and Oman blocked: [bdnews24](https://bdnews24.com/diaspora/e5dfaf80f9fa)
- **Saudi Arabia:**
  - Labor Law (English): [HRSD](https://www.hrsd.gov.sa/en/node/5575978)
  - M/44: [ILO NATLEX](https://natlex.ilo.org/dyn/natlex2/r/natlex/fe/details?p3_isn=117438) and [HRSD notice](https://www.hrsd.gov.sa/en/media-center/news/وزارة-الموارد-البشرية-والتنمية-الاجتماعية-تعلن-عن-بدء-سريان-تعديلات-نظام-العمل)
  - Domestic Workers Regulation: [HRSD PDF](https://prod.hrsd.gov.sa/sites/default/files/2024-09/Regulation%20for%20Domestic%20Workers%20and%20Those%20in%20Similar%20Positions.pdf)
  - No minimum wage; the 2024 replacement of Decision 310/1434: [ILO country profile](https://www.ilo.org/media/481841/download)
- **UAE:** Federal Decree-Law 9/2022 at [uaelegislation.gov.ae](https://uaelegislation.gov.ae/en/legislations/1593/download); FDL 21/2023 via [u.ae](https://u.ae/en/information-and-services/jobs/workplace-regulations/domestic-helpers)
- **Kuwait:** Law 68/2015, per [Migrant-Rights.org](https://www.migrant-rights.org/2023/09/a-comparison-of-end-of-service-benefits-for-domestic-workers-in-the-gulf/)
- **Maldives:**
  - Employment Act: [LRA consolidated English](https://lra.gov.mv/employment-act-2-2008-english)
  - Minimum Wage Order: [trade.gov.mv](https://trade.gov.mv/wp-content/uploads/2023/05/minimum-wage-order-en-v01.pdf)
  - 8th amendment: [President's Office](https://presidency.gov.mv/Press/Article/31469)
- **Jordan:**
  - Labour Law (English): [Ministry of Labour](https://www.mol.gov.jo/ebv4.0/root_storage/en/eb_list_page/labor_law_no_8_of_1996.pdf)
  - Amendments to 2019: [WIPO Lex](https://www.wipo.int/wipolex/en/legislation/details/20568)
  - Migrant minimum wage and fees (2021, re-check): [Recruitment Advisor](https://www.recruitmentadvisor.org/law/id/jo/20032/20032/55)
