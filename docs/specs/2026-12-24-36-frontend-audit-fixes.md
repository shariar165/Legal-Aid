# Spec 36: frontend audit, and everything it found

## Context
A full check of `web/` at `3622e2e` (production build, backend in fake mode, two cached samples on the live site) found
ten bugs on or near the demo path, fourteen smaller ones, a few colours that said the wrong thing, out-of-date text on
/docs and packages with known vulnerabilities. The user asked for all of it to be fixed before the backend gets the same
check. The report with where each one was seen is the Claude Doc "Jukti frontend audit"; the numbers below are its.

No backend file and no prompt changes here, so the warmed samples keep replaying.

## One cause behind several bugs: a page you left is still alive
With `cacheComponents`, Next keeps a visited page mounted and hidden, state included. A spinner that was on when you left
is still on when you come back. `lib/useOnLeave.ts` runs a reset as the page is hidden; the start page, the sign-in form,
the account menu and the phone app use it. Anything that starts work from the address (`?tour=1`, `?try=`) uses
`router.replace`, so Back does not start it again.

## What changed

| # | Problem | Fix |
|---|---|---|
| 1 | After one analysis the start page came back frozen | `CounselStart.tsx` clears its busy state on leave |
| 2 | After sign-out the form still held the password; the next **Sign out** was dead | `AuthForm.tsx`, `Account.tsx`: cleared on leave, sign-out is a full page load, a failed sign-out is said |
| 3 | The Memo's clause numbers were off by one | `lib/labels.ts` `clauseRefs`: the number printed on the contract, everywhere. "Part B · 1" only where a number repeats (the EPZ sample), "Opening part" before clause 1, the position where a paper has no numbers |
| 4 | "Unanimous 2–1" | `benchWords` in `lib/labels.ts`, one wording for every view, in both languages |
| 5 | "100% passed" was typed into the code | `memoCitations`: worked out from the ledger, warnings named |
| 6 | A one-second drop ended a run, or doubled its counters | `useAnalysis.ts`: the event list starts again with each connection (the server replays from the first event), late answers of an earlier run are ignored, the status check is retried for about 30 s |
| 7 | A sleeping server left every page empty for good | `lib/useLoad.ts`: keeps asking for about a minute with "waking up" on screen, then offers a retry; coming back online asks again |
| 8 | Back could not leave the judges' tour; its card covered the evidence | `router.replace`; the card sits bottom left, as wide as the contract sheet under it |
| 9 | Counsel offered "a phone photo" the live server cannot read | `submitFile`: read on the device when the server has no OCR, for the contract and for the employer's policy |
| 10 | A broken pill in "আরও বিকল্প" | two classes with one name; the second is now `.moreLines` |
| 11 | The phone's Back button left the site | `CitizenApp.tsx`: each screen is a history entry (`/`, `/#samples`, `/#run`, `/r/<id>`) |
| 12 | No way out of a running analysis | a back button; a late result no longer pulls the reader back |
| 13 | A wrong salary did nothing | the reason is said under the box |
| 14 | Bangla digits did not appear in number boxes | text inputs with a decimal keypad; `parseAmount` reads both |
| 15 | The Memo table cut off its own text | a row group per risk, the fix on its own line, nothing clipped from 360 to 1920 px, small cards on a phone |
| 16 | "Where they disagree" listed eight unanimous risks | disputes about the law come first, "rate it differently" is its own heading, dropped risks are left out, three are shown |
| 17 | Print printed whichever tab was open | it prints the Memo |
| 18 | Offline errors were read from Chrome's wording only | `OfflineError` for any failed fetch |
| 19 | Sign-in was English only | both languages, following the saved choice |
| 20 | The framework's own 404, and no page for a crash | `not-found.tsx`, `error.tsx`, `global-error.tsx`, both languages on one page |
| 21 | The Case Desk hid the Law column on a phone | told, paper and law are stacked |
| 22 | Word files were offered but could not be picked | `accept` has `.docx,.txt` |
| 23 | ✕ deleted a saved analysis at once | it asks first |
| 24 | A refresh lost the tab and the council's answers | the tab is in the address; the chat is in `sessionStorage`, cleared at sign-out |

Found while testing the fixes, and fixed too: the phone result hid the fourth action and showed a heading over an empty
list for a clean contract; the Critical pill, the pay bar and the whole phone hero printed as pale text on white; the
second avatar style overrode the first.

**Colour.** Take-home pay is red when the backend says `below_minimum` or `over_cap` (never from a comparison of our own:
the minimum is about pay before deductions). Critical is a solid pill and High's tint is deeper, so the three levels stay
apart for red-green colour-blind readers. The minimum line has a dark casing. /docs charts are forest and gold.

**/docs.** Four model families and the models `config.yaml` really calls, nine countries, names instead of `PB-NO-FORUM`
and `sa_domestic`, the whole coverage table in view, and "the server is waking up" instead of a `uvicorn` command.

**Also.** Next 16.5.3, React 19.3.1, Recharts 3.11.3 (`npm audit`: 10 issues → 0). A share picture
(`scripts/og-image.html`), a web manifest whose install offer stays in the browser's menu, and the parts of a content
policy that need no nonce.

## Decisions
- Money stays as the contract writes it, in Latin digits, in both languages (spec 20). Counts use Bangla digits in Bangla.
- The event list restarts on each connection because the server replays from event 0. If the API ever resumes from
  `Last-Event-ID`, `useAnalysis.ts` has to append instead.
- ESLint 10 and TypeScript 7 wait: both are major versions.

## Left for the backend pass
Internal clause ids ("Clause C4") inside sentences the engine writes, the fallback letter's voice, and the `control`
sample's description.

## Verification
`npm run lint`, `npx tsc --noEmit`, `npm test` (16), `contrast.py`, `npm run build`, and `shot.py audit-all --against
phase6-final` (`docs/design/audit/frontend-audit.md`). Every row of the table was replayed in Chromium against the
production build: each fix twice (first visit, and after coming back), with the event stream cut, a 1-second and a
7-second outage, and the backend stopped and started. Safari and Firefox were not run.
