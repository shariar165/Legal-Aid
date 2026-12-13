---
name: warm-cache
description: Warm Jukti's (formerly Ain Copilot) LLM replay cache with live Groq/OpenRouter calls after prompts, model ids or hero documents change, staying inside the free quota. Use before a demo or a Docker/HF Spaces build.
---

# Warm the LLM replay cache

The cache key covers the provider, model, messages, temperature and task, so a prompt edit makes old entries
unreachable. Replay mode (`AIN_LLM_MODE=replay`) only uses this cache, so the demo then runs offline at 0 tokens.

1. Check the keys are in the root `.env` (`GROQ_API_KEY`, `OPENROUTER_API_KEY`). Never print them.
2. From `backend/`: `AIN_LLM_MODE=live python -m scripts.smoke_live --docs 1`. It checks every model id against the providers'
   `/models` lists, runs one hero document and prints the OpenRouter free quota left. OpenRouter allows 50 free
   requests a day; a full bench costs 6.
3. Repeat with `--doc <name>` for each remaining hero document, checking the quota between runs. Stop when the quota
   is low and continue after UTC midnight.
4. Report per document: clauses, off-playbook risks, dropped restatements, calls, fallbacks and time. Say plainly if
   any seat fell back to Groq.
5. Cached fallback answers are served before the primary is tried. To list them, run
   `AIN_LLM_MODE=replay python -m scripts.warm_clean <sample_id> --dry` (no network, deletes nothing); to purge them,
   add `--purge`, then
   `AIN_LLM_MODE=live python -m scripts.warm_clean <sample_id>` to refill from the configured models (it stops at a quota reserve).
6. When a seat keeps falling back (a free model returning 429), add `--keep-backups`: answers already cached are kept
   and only misses go live; a backup given live is retried on every pass but the last, which keeps it labelled, so a
   replay server still answers from the cache. A run that stops on the quota reserve puts back the backups its passes
   deleted and no later pass replaced, so stopping early leaves no key empty.
