# Spec 37: backend audit, and everything it found

## Context
The second half of the audit the user asked for (spec 36 was the frontend). `backend/` was read in full at `0311401`,
636 tests passing. Most problems below were first reproduced on a copy of that code; the rest are plain from reading it.
The tests and evals were green because they use our own clean documents and models that always answer. What people really
upload is a Word file with its pay in a table, a form filled in by hand, a PDF with a blank last page, on a day when the
free quota is gone.

**The constraint that shaped everything:** the warmed answers of the live samples are found by the exact prompt. So no
prompt text changes here, and the shield, the readers and the fact patterns must give the eight samples the same text as
before. That is checked, not assumed (see Verification).

## The worst ones: silence read as safety
**A file nobody could read.** It went through the whole pipeline and came back with no risks. For a worker that reads as
"this contract is fine". An empty file, a UTF-16 text file from Notepad and a page in an old Bangla font all did it, and a
Word contract lost its pay table without a word. `ingestion.Unreadable` now stops the run, with a sentence written for the
person and a code the web app turns into both languages and a next step.

**Judges nobody could reach.** Gate 3 rightly holds back a claim no judge could check. But when every judge route was down
(the free quotas run out), that was every claim, so the demo contract that keeps the passport and takes half the pay ended
with "No serious danger was found". Now such a run fails as "busy", and a rerun picks up its cached answers. If only some
claims were held back, the result is shown with `AnalysisResult.unfinished`: how many possible dangers were not checked,
whether the second review was cut short, whether the employer's policy could not be compared. Both screens show it above
the result, the Word memo opens with it, and the tool server passes it on.

## What changed

| # | Problem | Fix |
|---|---|---|
| 1 | Files with no readable text came back as "no serious danger" | `Unreadable` with the codes `unreadable`, `locked`, `scan`, `old_font`, `no_text`, `too_long`; texts in `web/src/lib/errors.ts` |
| 2 | Word's automatic numbers, tables, form fields, text boxes and tracked insertions were left out | `agents/word.py` walks the document's own XML; a table row reads "Basic salary: RM 1,200" |
| 3 | One blank or nearly blank page made the hosted server refuse a whole PDF | only a page that is a picture needs OCR; letters without Unicode and Bijoy fonts are recognised |
| 4 | "RM," with no number crashed the run; the first amount in the pay clause was the salary, even an overtime rate, a fine or a deduction | `agents/pay.py` reads an amount by the words around it |
| 5 | RM 65 a day was "below RM 1,700 a month"; a yearly figure passed as a month's pay | `DocFacts.pay_period`: such pay is not compared, and the memo and the to-do list say so |
| 6 | "SR 1,000", "৳", "BD 120", and "$" in Singapore were not read, or read as US dollars; "BDT 5,000 a month" was taken from a salary in ringgit | `currency_signs` in `countries.yaml`, used only for that country's contracts; a deduction in another currency is left out |
| 7 | Names, phones and ids passed the shield in common forms: "নামঃ", "পিতা:", tables, "holder of", Gulf phones, IBAN | new patterns in `agents/pii.py` |
| 8 | A name with a label only under the signature was sent to the models in every other clause | a full name found once is hidden in the whole document, clause by clause |
| 9 | A blank form line ("Name: ______") or a law with the word নাম-ঠিকানা set off the last guard, which then refused every model call of the run | the shield repeats until the guard finds nothing; the hyphen no longer counts after a Bangla label |
| 10 | A failed run could go back to "running" and never end | the tasks still waiting are cancelled |
| 11 | An outage also withdrew risks for good on a re-check or a promise check, called the plain chatbot wrong where nobody had judged it, and showed "0 contradictions" for a policy no model had compared | `GateResult.unchecked`, `critic.held_back`; nothing is changed or stored, the endpoint answers 502 |
| 12 | A deleted analysis was written back by an answer still on its way; a council answer saved over a contract length the user had just confirmed | one shared result object per analysis, one save or delete at a time, written to a side file and renamed |
| 13 | Nothing limited parallel work on a 0.5 GB server: each sign-in took 64 MB, an upload was read before its size was checked, finished runs stayed in memory | two password hashes at once, 10 runs at once (then "busy"), a limit on the body as it arrives (2 MB where no file is sent), 30 finished runs kept |
| 14 | One page scanned by a phone app took 535 MB, on a server that then refused it; 211 KB of a Word file could unzip to 2.7 GB | a server without OCR no longer draws a scan, one with it draws no more pixels than OCR uses; a Word file is measured before it is opened (`word.oversized`) |
| 15 | A provider's HTML error page, `message: null` or a date in `retry-after` ended the run; half an emoji in an answer failed it at the very end, and again on every retry from the cache | read as an empty answer, so the next route is asked; half characters are dropped |
| 16 | "Clause C5" in sentences, where the contract says 4 | `naming.for_reading` when a result is served or exported, `withClauseNumbers` for council answers |
| 17 | The fallback letter told the agency "Always keep your passport yourself"; a missing memo part printed "None"; an EPZ note stood under contracts from elsewhere | the letter names each problem; parts come from the template; the note needs the EPZ pack |
| 18 | Failed runs were listed as saved analyses; the salary could be sent after the run had gone on, and looked accepted | hidden from the list; answered with 409 and said on screen |
| 19 | The privacy receipt left out the calls of a council that then failed; the tool server kept an encrypted copy of each contract that nobody could open or delete; one locked database ended the 7-day guest cleanup | recorded; deleted after the answer; tried again |
| 20 | `AIN_LLM_MODE=repaly` ran live and spent the quota | refused at start, like `AIN_LEDGER` |

**Packages.** Pillow 13.0.0 (43 advisories in 12.3.0), diskcache 5.6.4 (a pickle advisory that needs write access to the
cache folder; a cache written by 5.6.3 was read back with it), python-multipart 0.0.37, and patch releases of pydantic,
PyYAML and numpy. `pip-audit` still names one advisory in Pillow with no fixed version, in ImageMath, which Jukti does not
use. Photos are opened as JPEG, PNG, WebP, BMP or TIFF only, and not at all on a server that cannot read them.

## Decisions
- **Clause numbers change when a result is served, never when it is stored.** Prompts and saved results keep our ids, so
  the warmed answers and older results still match.
- **Bijoy text is refused, not converted.** A wrong digit in a salary is worse than asking for a photo.
- **Pay by the hour is not turned into a month.** The hours would be a guess, and the result would look like a fact.
- **One judge missing is a note, all of them missing is a stop.** A run that ends with nothing standing and something
  unchecked is not a result. A risk held back is counted for the worker and named only in the memo's caveats.
- **The shield may hide too much beside a label, never a term of the contract.** So a one-word name, a company and a job
  title are not looked for in the rest of the text, and "P.O." and "P.S." are not address labels.
- RapidFuzz 4 waits: it could change quote scores, and with them gate G2.

## Left open
- The live letter says "our worker" (the prompt's voice). Changing it means a new prompt and a new warm-up.
- A judge that rates one step apart from the others still marks a risk for a lawyer; the threshold is a bench decision.
- Reading a scanned PDF on the phone, several photos of one contract, and Bijoy conversion with its own test set.
- Malaysia's minimum wage goes to RM 2,000 in June 2027 by the 2027 budget. The corpus needs the new Order's text when it
  is published.

## Before deploying
1. `AIN_LLM_MODE=replay AIN_LEDGER=1 AIN_DENSE=0 python -m scripts.replay_check` on the machine with the warmed cache. The
   guard used to refuse two sections of the Trafficking Act 2026 (s.21, s.28), so a sample that retrieves one could now ask
   a question it has no recorded answer for. If one is listed, `warm_clean <sample>` records it.
2. The backend first, then the web app. In between, an old page shows a new code as "could not be completed", with the
   server's sentence under Details.

## Verification
- `python -m pytest -q`: 861 passed (636 before), and the whole suite passes at each code commit of the branch.
- The eight samples, old code against new: facts, clauses and text of every demo document identical, and
  `scripts.prompt_hashes` unchanged with `AIN_LEDGER` 0 and 1. `eval.run_eval` (fake) prints the same table.
- 40,000 random mixes of labels, values and separators through the shield: the last guard finds nothing left. The numbers
  Word prints were compared with LibreOffice's own text export.
- Browser, against the new backend: `shot.py audit-all --against frontend-audit` (132 states, 0 axe violations,
  `docs/design/audit/backend-audit.md`; /docs is longer there only because that machine had a local eval result), then
  each new message on a phone in both languages, the notice after an outage in both themes, and a Word contract with its
  pay in a table in Citizen and Counsel.
- Not run: anything live. No key was used, so the free models, the warmed cache and the deployed site are unchecked.
