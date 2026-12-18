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
