# Spec 38: what a new contract showed on the live site

## Context
On 2026-12-24 a contract nobody had tuned for (an Omani steel-fixer contract, made-up parties, six planted problems) was
run on the live site. It took 30 minutes and found 3 of the 6. The user approved fixing the four faults behind that on a
branch, for review. No live model was called for this work.

**The constraint:** the warmed answers of the samples are found by the exact prompt, so no sample's prompt may move.

## What was wrong, and what changed

| # | Fault | Fix |
|---|---|---|
| 1a | "The Worker shall not complain to BMET, the Embassy, the labour office or any court" was missed: the trigger knew only "shall not file any complaint" | PB-CLAIM-WAIVER and PB-NO-FORUM know the ban in other words, English and Bangla. Triggers now read text with one Bangla letter form and with a PDF's line breaks as spaces (`risk_analyst._plain`) |
| 1b | "If he leaves he shall pay RO 300.000" was missed: PB-PENALTY is off for migrant contracts, and the Adversary's version cited law that did not support it | new rule PB-EXIT-CHARGE, on Contract Act s.74, ILO C029 and two voluntary standards |
| 2 | "Every month the Employer shall deduct from the Worker's salary (a) … (b) …" gave no deductions, so no take-home pay and no cap check. A debt ("the levy of RM 1,200") or what is left ("left with RM 1,300 per month") was read as a monthly cut | `pay.deductions` asks whether the month is said of the cutting; the salary a cut comes from is no longer taken for the amount; totals and debts are left out |
| 3 | A model read "RO 20.000" as twenty thousand, and the memo repeated it. Our own figures dropped fractions ("RO 90.500" showed 90) | `pay.plain`: models read "RO 20"; the reader keeps the contract's own text. `naming.amount` and `web/src/lib/money.ts` show a fraction when there is one |
| 4 | Regal's free model took 3 to 6 minutes an answer, and the queue behind it up to 17 | `scheduler.slow_after_s: 90`: such a model is left for the next route and cools for 10 minutes, labelled "too slow" |

## Decisions
- **PB-EXIT-CHARGE stands aside (`unless`)** when PB-RECRUIT-FEE has named the clause, and it is not in the Adversary's
  list of what the playbook covers. That keeps the samples' prompts still.
- **The rule does not call the charge illegal.** Saudi Labor Law Art. 77 lets a contract set compensation. The card says that
  only reasonable compensation is due under the Contract Act, not automatically the full sum.
- **"From the monthly salary RM 3,000" stays unread.** The salary is monthly there, not necessarily the amount.
- **The last route has no time limit.** A slow answer is better than none.
- The policy's amounts are rewritten like the contract's, or "RO 20" against "RO 20.000" would look like a contradiction.

## Verification
- `pytest`; the replay check under Railway's flags against main; `eval.run_eval` (fake); web lint, build, test.
- 84 deduction wordings, 44 of them written after the reader: 83 right. The one missed names the cut only after the amount.
- `eval.timing_sim` on the Oman contract with Flint at about live speed: 41 minutes without the limit, 5 with it.
- A Windows fix on the way: one test was named after a whole PDF, which Windows cannot hold.

## Left open
- **Not tried with live models.** The new rule's claims still have to pass the live judges.
- **The Malaysian sample's RM 5,000 penalty is still not a danger of its own:** it shares a clause with the recruitment costs.
  Removing `unless` shows it, and needs about 23–30 new live answers for each of `migrant_text` and `migrant_photo`.
- **Regal will often be the backup** (gpt-oss-120b) while Flint is slow. With Sunny on gpt-oss-20b, two of three judges are
  then one model family; the verdict already says so.
- A cut given as a percentage ("10% of the salary") is not read.
