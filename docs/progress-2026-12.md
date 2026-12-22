# Progress notes, December 2026

Short notes from Claude Code while the owner is in exams (until 2026-12-26). Newest at the bottom.

## 2026-12-17 · Warm, first try
- Backup: `backend/.cache/llm-backup-2026-12-17` (1,645 entries, integrity OK).
- `migrant_sa`'s warm was stopped in its second pass because the PC was low on memory. No cached answer was lost.
- Replay check (`AIN_LEDGER=1`, `AIN_DENSE=0`): `migrant_sa` 9 → 5 misses, `migrant_sa_policy` 7 → 3. The other four samples
  have 0.
- Flint v1.1 (Regal) answered 5 of 6 finished calls empty ("reasoning used up the token budget"), so most new Regal reviews
  are labelled Groq backups.

## 2026-12-18 · Warm finished, deployed
- **Warm:** `migrant_sa` (3 passes, 20 min), then `migrant_sa_policy` (only its memo was missing). OpenRouter 50 → 44.
- **Replay check** (`AIN_LEDGER=1`, `AIN_DENSE=0`): 0 misses on all six samples. Labelled backups: `migrant_sa` 14,
  `migrant_sa_policy` 28, `rmg_epz` 1, the others 0. Cache backup: `backend/.cache/llm-backup-2026-12-18`.
- **Deployed `main` (eaf340e):** Railway `367077f0` (`AIN_LEDGER=1` was already set), then Vercel production. To roll back,
  redeploy Railway `749f881b`.
- **Live checks:** `/api/health` has 1,188 sections, `four_ledgers` true, Regal on Flint v1.1 (status ok). `rmg_epz` (58 calls),
  `migrant_sa` (86), `migrant_sa_policy` (141), `migrant_text` (108) and `control` (14) all ran with 0 live calls.
  `migrant_photo` was not run on the live site; it has 0 misses in the local replay check.
- **Login:** I found no saved judge account, so I tested a judge's path with a new one: guest run, sign-up, sign-out, wrong
  password refused, sign-in, analysis kept. The test account `livecheck-af79cc27@example.com` is still in the live database.
- **Not committed:** `backend/demo/comparisons.json` is written by each warm and ships from the working folder, but it has
  never been in git. A deploy from another checkout would lack it.

## 2026-12-18 · Spec 33 step 1.2 merged (PR #61)
- A Saudi housemaid's contract now switches the Labor Law off (Art. 7) and is checked against the Regulation for Domestic
  Workers: 23 articles, corpus 1,188 → 1,211 sections. New sample `migrant_sa_domestic`.
- An earlier session had left most of it uncommitted in `D:/jukti-domestic`; I finished that work.
- **Gates:** 1: 557 tests passed. 2: no failed check, ledger off and on. Prompt hashes and replay check: the six existing
  samples did not move. 3: no new axe violation; the one left is already on main and PR #58 fixes it.
- **Found by reading the screens:** two lines said the Labor Law was checked for the housemaid. Fixed in the PR.
- **Next for it:** the night warm, then a deploy once the replay check shows 0 misses. `main` now holds a sample that is not
  warm, so do not deploy `main` before that.

## 2026-12-18 · Web PRs merged: docs-coverage (#59), law-alerts (#58)
- **#59:** `/docs` has a live coverage table. Gates on this PC: 559 tests passed, 0 axe violations. One conflict in
  `AI_USAGE.md`, resolved with today's corpus count.
- **#58:** law-change alerts. Gates on this PC: 584 tests passed, 0 axe violations with alerts on and off; prompt hashes did
  not move. I fixed one fault first: after a corpus rebuild and a re-check, the banner still said our copy was not updated.
- **Alerts are still off** (`alerts.enabled: false`). To turn them on, set `AIN_ALERTS=1` on Railway. That is your decision.
- **eos-projection:** no PR or branch on GitHub yet.
- **Not touched, as you did not name them:** #57 (scratched counter) and #48 (live eval snapshot).
- Both merged PRs go out with the next deploy, after the housemaid sample is warm.

## 2026-12-18 · Step 2.1 merged: the Maldives (#62)
- **Added:** 29 sections of the Maldives' Employment Act, a fictional mason's contract, and the country in detection,
  routing and the calculator. The corpus is now 1,240 sections.
- **Gates:** 601 tests passed; the gold set has no FAIL; the seven existing samples did not move; 60 pages with 0 axe
  violations.
- **The law text is dated.** The newest official English text stops at September 2022. Two later amendments are missing: the
  Eighth (2024) and a Ninth (March 2026, termination) that the spec did not know about. Every Maldivian citation shows the
  "amended" warning, and I left out the quota and work-permit sections.
- **No minimum wage is shown**, because the order covers only "workers other than expatriate employees".
- **For you to check:** the one-third cap in s.55 covers lodging, goods, loans and advances, not every deduction. The app
  compares it with the contract's total deductions, as it already does for Kuwait and Oman. README says so.
- **Also fixed:** "text as of <date>" in the evidence panel showed the day we fetched a law. It now says "text fetched".

**Next:** warm `migrant_sa_domestic` tonight at 22:07, finish it after 06:00 on Dec 19, then warm `migrant_mv`.
**`main` must not be deployed until both have 0 misses.** Phase 6 comes after that deploy.
The warms start only while this Claude Code session stays open on the PC.

## 2026-12-18, evening · #63 and the Maldives cap merged
- **#63 (end-of-service, step 3.3):** 617 tests passed, all 8 samples' prompt hashes unchanged, and the full `audit-all`
  (132 pages, every state) has 0 axe violations. Merged. No warm needed.
- **Maldives cap:** only lodging, goods, loans and advances count towards the one-third cap. With none of them there is no cap
  finding. 635 tests passed; 36 pages with 0 violations. Merged.
- **Our reading, for you to check:** food the employer charges for counts as goods ("merchandise sold to an employee"). With it the
  sample is at 36.7%; without it, 23.3%, and the cap finding would go.
- **Mistake caught:** my first audit of the cap change ran against #63's server. The screenshot showed the old sentence, so I
  restarted the servers and ran it again. The saved audit is the second run.
- **Deploy plan:** `AIN_ALERTS=1` is set on Railway with `--skip-deploys` just before the deploy. The deploy waits until
  every sample, the housemaid and the Maldives included, has 0 misses.
- **Left alone:** #48 until Phase 6.4, #57 until after Dec 24.

## 2026-12-22 · Phase 6, short version
- **Warm:** `migrant_sa_domestic` 11 → 0 misses. `migrant_mv` still has 79, so it is hidden from both galleries (#66).
- **Deployed once**, from `phase6-gallery` (main + #65 + #66): Railway `1b354e84`, then Vercel. `rmg_epz` and the housemaid
  replay with 0 live calls on the public site.
- **PRs to merge, in this order:** #66 (includes #65), then the README and audit PR. #48 is closed (older than what `/docs`
  shows). #57 is still open.
