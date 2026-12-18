# Progress notes, December 2026

Short notes from Claude Code while the owner is in exams (until 2026-12-26). Newest at the bottom.

## 2026-12-17 · Warm, first try
- Backup: `backend/.cache/llm-backup-2026-12-17` (1,645 entries, integrity OK).
- `migrant_sa`'s warm was stopped in its second pass because the PC was low on memory. No cached answer was lost.
- Replay check (`AIN_LEDGER=1`, `AIN_DENSE=0`): `migrant_sa` 9 → 5 misses, `migrant_sa_policy` 7 → 3. The other four samples
  have 0.
- Flint v1.1 (Regal) answered 5 of 6 finished calls empty ("reasoning used up the token budget"), so most new Regal reviews
  are labelled Groq backups.
