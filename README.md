<img src="web/src/app/icon.svg" width="72" alt="যুক্তি logo: the matra of যু is the beam of a balance">

# যুক্তি · Jukti

**Live demo: [jukti-bd.vercel.app](https://jukti-bd.vercel.app)** (also [ain-copilot.vercel.app](https://ain-copilot.vercel.app)) · Citizen mode at `/`, Counsel mode at
[`/counsel`](https://ain-copilot.vercel.app/counsel), docs and system status at [`/docs`](https://ain-copilot.vercel.app/docs)

### For judges

**Fastest path: [`/counsel?tour=1`](https://jukti-bd.vercel.app/counsel?tour=1).** It runs the Malaysia sample, no
sign-in needed, and walks through four stops: told · paper · law, a dropped citation, how the council voted, and the
plain-chatbot comparison.

| The brief asks for | Where to see it | Click |
|---|---|---|
| A raw legal document in, including messy input | Citizen `/`: the **phone photo** sample (a Bangla/English contract photographed, read with OCR) | `/` → *Phone photo* sample, or upload your own PDF / DOCX / photo |
| At least 3 **non-obvious** compliance risks | Counsel › **Memo**: the "Risks at a glance" table, "N risks · M non-obvious", the ✓ "Non-obvious" tag and each card's "Why it is easy to miss" | `/counsel` → any sample → *Memo* → *Non-obvious only* |
| A **verified memo** that cites real statutes | Counsel › **Memo** (each citation links to the official text, with who ratified an international instrument) and the **DOCX** | *Memo* → *Download memo* |
| *How* each citation was verified | Counsel › **Checks**: every claim through 4 gates (exists & applies, quote fidelity, entailment by a bench of 3 model families, still in force), with dropped claims kept and shown | *Checks* → a group marked "dropped" |
| Genuinely **multi-agent**, with a visible trace | Counsel while a run is live: one lane per agent, risk cards that flip to verified or dropped; afterwards *Checks* › *Agent activity* | Start any sample in `/counsel` and watch |
| Better than one prompt | Checks › **Compare with a plain chatbot**: the same question, one plain prompt, its citations through the same gates | *Memo* header line, or *Checks* → *Compare* |
| The **right law for the person**, not only the country | The Saudi **housemaid** sample: Labor Law Art. 7 excludes domestic workers, so the Router turns the Labor Law off and applies the Domestic Workers Regulation. The plain chatbot cites the Labor Law anyway: all 4 of its citations that Jukti can check belong to a law that does not govern this contract | [`/counsel?try=migrant_sa_domestic`](https://jukti-bd.vercel.app/counsel?try=migrant_sa_domestic) → *Checks* → *Compare* |
| What it covers, and what it does **not** | [`/docs#coverage`](https://jukti-bd.vercel.app/docs#coverage): every rule against every destination country, live from the corpus. A gap is shown as a gap, and "no such law" links to its source | `/docs` → *Coverage* |

*যুক্তি* (jukti) is Bangla for reasoning, the argued case. The logo's balance beam is the *matra*, the headline that every Bangla letter hangs from: the contract is weighed against the law, and both sides are shown.

*Formerly Ain Copilot. Internal identifiers keep the old name so deploys and MCP configs keep working: the `ain` Python package, `AIN_*` env vars, the `ain-copilot` MCP server id, `ain://` resource URIs, the Docker tag and the `ain-copilot` Vercel project.*

**A multi-agent legal copilot for Bangladesh.** It reads a raw contract (PDF, DOCX, text, or a phone photo in Bangla or English) and finds non-obvious compliance risks. It then writes a memorandum in which **every legal claim has been verified against official statute text**. One engine serves two views:

- **Citizen mode** (`/`) is for a migrant worker on a phone. It works in Bangla and can read every answer aloud.
  - **While it works:** a Bangla ticker says which agent is working. The real take-home pay appears as soon as it is
    computed, before the law checks end. A blurry salary figure in a photo is confirmed by the worker.
  - **The result opens by itself, summary first:** the money, the things to do now (four at most), and a button to the
    letter for the recruiting agency. Then every danger (4 shown, the rest one tap away), the labour law of the country of work, where
    to get help there, and a line saying how many legal claims were checked and how many were left out.
- **Counsel mode** (`/counsel`) is for a lawyer, NGO caseworker or factory compliance team. No sign-in is needed.
  - **While it works:** one lane per agent lights up, and each risk appears as a card marked "Checking the law…". The card
    then turns ✓, or ✕ in red with the gate that dropped the citation.
  - **Case Desk:** each term (salary, deductions, recruitment cost, passport, hours…) sets what the worker was told
    against the paper and the law, with an evidence file per row.
  - **Memo:** a table of every risk (severity, the clause number printed on the contract, law with who ratified it, fix,
    a "Non-obvious" tag), filters, then the IRAC cards. Download it as a DOCX laid out like a lawyer's memo.
  - **Council:** where the three judges disagree comes first. Question them in English or Bangla, let them deliberate,
    and read the Chief Justice's ruling.
  - **Checks:** every legal claim through the 4 gates, grouped by risk, with dropped claims kept. It also has the live
    agent activity, the comparison with a plain chatbot (precomputed for the samples) and a privacy receipt.

> Decision support, not legal advice.

### Scope: a focused niche, on purpose

Jukti is built for one kind of document: **employment and migrant-worker contracts**, plus the buyer–supplier agreements that bind Bangladeshi factories (RMG, EPZ). About a million Bangladeshis go abroad for work each year, and most sign an English contract they cannot read. Garment workers' rights depend on whether the factory is inside an EPZ. Its playbook, corpus and verifier cover exactly that ground: labour, migration, trafficking, wage, FX and data law of Bangladesh, the ILO conventions and the law of the 9 main destination countries.

A general commercial document (NDA, MSA, lease) still runs, but only the general checks apply: Contract Act, foreign exchange and data transfer. The Router marks it **"Outside Jukti's focus"** in both views instead of pretending to a full review.

---

## Why it is different

| | |
|---|---|
| **Citations can't be made up** | The agents may cite only `citation_id`s returned by retrieval over our own corpus. A citation produced any other way is rejected before verification. |
| **4-gate verifier** | Every claim passes four gates. **G1** checks that the section exists *and applies* to this document. **G2** checks quote fidelity. **G3** checks entailment, judged by a different model family that sees only the section text. **G4** checks that the law is still in force. Dropped claims stay visible in the ledger. |
| **Virtual Bench** | High and critical claims go to 3 judges from different model families (Google Gemma 4 and Recursive Flint v1.1 on OpenRouter's free tier, Alibaba Qwen 3.8 on Groq). They review each other anonymously, and a Chief Justice (GPT-OSS 120B on Groq) writes a majority opinion and records any dissent. Disagreement raises a ⚠ human-review flag (with `human_review_on_wide_spread`, only a verdict split or a severity spread of two or more notches does; a one-notch spread is shown as a range such as "medium–high"). A 1–1–1 verdict split is labelled "split", never "majority", and does not pass the entailment gate. Each opinion records the model that actually answered; if a fallback leaves two judges on models of one family, the ruling, trace and ledger show "same family (fallback)". A judge whose call fails on every model route gives "no opinion" and does not vote, and the claim is flagged for human review; with fewer than two opinions the bench has no quorum, the single-judge check decides, and the risk keeps its own severity. A judge outage never fails the analysis (if no judge at all can be reached, the claim is dropped, not shown). |
| **LLM Council** | The three judges are labelled by their reasoning lens, with a persona name as flavour: **Remedies** (Sunny, the Constructive AI) looks for remedies, exceptions and ways to fix the clause, and leans lenient on borderline severity; **Text** (Regal) tests the strict wording and definitions, element by element, and holds its view; **Enforcement** (Grey) asks how an employer could exploit the clause and whether the worker could really enforce the right, and leans harsh. The one-notch severity leans can be dropped with `bench_leans: false`, keeping lens and voice. With `severity_rubric: true` all three rate severity by one written rubric (critical: criminal offence, forced-labour indicator, passport or liberty withheld; high: statutory entitlement denied or major money loss; medium: right restricted but a remedy available; low: procedural or documentary), and the lens shapes only the reasoning and the advice. The lens shapes severity, reasoning and chat only. The **verdict** (does the statute text support the claim?) is one neutral test, worded identically for all three judges and decided from the text alone; a test checks the prompts stay identical. In Counsel mode you can question them in English or Bangla; each answers in character with a one-line position and a confidence level, only from the redacted analysis, and may cite only sections that passed verification. **Deliberation:** after the first answers, the members respond to each other (agree, challenge or change position), then the Chief Justice writes a ruling: unanimous / majority / split, the consensus, the points still in dispute, and one next step. **Evidence gate:** a change of view counts only if something new supports it. Code, not the model, checks every revision: the member must name a section it may cite, or a contract clause, that it did not use in round 1, with a quote that passes the verifier's fidelity check (G2). Round 2 also shows each member 3-5 more in-force sections retrieved for the risk, plus the contract clauses, so there is something new to find. Anything else, including an undeclared change of severity, verdict or stance, is shown as "Moved under pressure: not counted", and that member's round-1 view stands for the Chief Justice and the counted tally. |
| **Real-world currency** | The corpus is the consolidated text as of Oct 2026. The 2012 Trafficking Act is **repealed**; the Critic re-anchors a stale citation to the 2026 Act and re-verifies it. Labour Act s.46 maternity leave now reads **60 + 60 days**, from the 2026 amendment. |
| **Country of work** | Bangladeshi workers go to many countries, so the labour law of 9 main destinations is in the corpus: **Saudi Arabia, UAE, Malaysia, Qatar, Oman, Kuwait, Singapore, Bahrain, the Maldives**. The country is found in the contract (English or Bangla, e.g. "সৌদি আরবে") or picked by the user. Each country's law adds to Bangladesh law and ILO standards: recruitment fees, passports, deduction caps (50% in Saudi Arabia, 25% in Oman and Kuwait…), the ticket home and the end-of-service gratuity. The worker also sees the Bangladesh labour wing to contact there. |
| **Employer's own promises** | The contract is checked against (1) **fair-recruitment standards** many employers sign up to (ILO General Principles, Employer Pays Principle, RBA Code; always marked *voluntary standard, not law*), (2) an **employer policy or handbook the user uploads**, and (3) the **published policy of a named company** (`corpus/companies.yaml`). A contradiction is shown only if the policy quote passes the same 4 gates as a statute: "The employer's policy says X; this contract says Y." |
| **Regime switch** | For a factory inside an EPZ, the Router turns **off** the Labour Act 2006 and applies the BEPZ Labour Act 2019 (s.3 gives it overriding effect). A Labour Act citation in an EPZ document fails G1. A Saudi **housemaid** contract is the second switch: Labor Law Art. 7 excludes "Domestic workers and those considered as such", so the Router turns the Labor Law off and applies the Regulation for Domestic Workers, with its own limits (deductions ≤ a quarter of the wage, 10 hours a day, a paid weekly day off). The worker sees the switch in Bangla and a link to the ministry's own Bangla page on domestic workers' rights. In another country a domestic contract keeps the general law, with a note that its domestic-worker law is not in the corpus yet. |
| **Valid abroad, void in BD** | A clash badge marks clauses that are normal under English or EU law but void in Bangladesh: non-competes (Contract Act s.27), shortened limitation periods (s.28), 150-day payment terms (Bangladesh Bank's four-month repatriation rule). |
| **Off-playbook risks** | Adversarial Counsel runs agentic RAG with bilingual queries, so it finds risks the YAML playbook doesn't cover. It gets the playbook's findings *and* its rule list, and must propose **clause interactions** (≥2 clauses and the mechanism), **dangerous gaps** or **regime conflicts**. A hypothesis that only restates a playbook risk or rule is dropped in code, and the drop is shown in the trace. Each search query gets its own share of the candidate sections, and the grounding model reads each section windowed on the hypothesis, not just its first lines. Offline, every hero document meets its own bar, and a test enforces it: 3 such risks, or 2 for the Malaysian and Saudi contracts. Two findings the Adversary used to raise there are now playbook rules: no forum to complain (`PB-NO-FORUM`) and, in Malaysia, no paid trip home (`PB-RETURN-COST`). Live, the bar is not always met (see Honest limitations). Examples: the passport kept by the employer while the worker must renew his own iqama; a Bangla "read and understood" line under English-only terms; a 30-day termination clause that could be used to dismiss a pregnant worker before maternity benefit is due; a buyer's multi-union clause that can't be performed inside an EPZ. |
| **Long documents** | Clauses are split at numbered sub-clauses ("12.3"), schedules and annexes. Any clause over 2,500 characters is cut at paragraph breaks. PDF running headers, footers and page numbers are removed. The Adversary reads a long contract **map → reduce**: each part (≈8,000 characters) is hypothesised on its own and returns a digest of its material terms. One reduce call then merges the parts and looks *across* the digests for interactions between far-apart clauses. Groq calls are paced under each model's tokens-per-minute budget, re-synced from Groq's own rate-limit headers. A request too big for that budget (413) goes to the backup provider. The ~25-page sample `long_migrant_msa.txt` hides a passport-deposit clause in Part 3 and an "absconding" penalty in Schedule 4; only the reduce step can link them. |
| **ILO supervisory comments** | Besides statutes and standards, the corpus holds verbatim **ILO Committee of Experts (CEACR) observations on Bangladesh**: C87 and C98 (2023, freedom of association and anti-union discrimination in EPZs) and C29 (2021, forced labour). They are cut from the ILO's own compilation. They pass the same 4 gates and are always labelled *ILO supervisory, interpretive, not binding*. |
| **Wage Truth Calculator** | Uses arithmetic only, no LLM. Example: RM 1,200 − RM 650 in deductions = **RM 550 take-home**, against the RM 1,700 legal minimum and the 50% deduction cap. |
| **Four Ledgers (চার খাতা)** *(behind `ledger.enabled`, off by default; `AIN_LEDGER=1` or `0` overrides it per deployment)* | For each term (salary, deductions, recruitment cost, hours, ticket, passport, contract length) it sets what the worker was **told** next to what the **paper** says and what the **law** says, and types each mismatch (`said_vs_paper`, `paper_vs_law`). What the worker was told comes in as structured fields on `POST /api/analyze` or `POST /api/jobs/{id}/promises`, which recomputes from the saved result with no model call. Law cells come only from claims that passed the 4 gates. A gap on pay or benefits becomes playbook risk `PB-PROMISE-GAP` (OEMA 2013 s.31(ঘ)), verified like any other risk. Added later through `/promises`, the risk is held back as *not verified yet* until `POST /api/jobs/{id}/promises/verify` runs the gates on it. A **projection** adds only lines with a verified citation (Malaysia sample: RM 500 × 36 months + RM 3,000 = RM 21,000 projected). Each line's basis is `projected` (contract term, rate on paper); `accrued`, for months actually worked, waits for payslips. It is labelled as not money owed and not a prediction of any award. The promise gap is shown separately. Break-even is counted month by month (RM 550 a month while the 12-month recruitment deduction runs, RM 800 after: at least 24.2 months) and is labelled a minimum, since it assumes all take-home pay is sent home. Amounts in two currencies are compared only through an exchange rate the user types. Spec: `docs/specs/2026-11-14-19-four-ledgers.md`. |
| **Privacy** | OCR runs locally (EasyOCR on CPU), so the photo never leaves the machine. A PII Shield redacts names, passport, NID and residence numbers, phones, bank accounts, addresses and dates of birth before any model call. A name found once, beside its label, a title or "son of", is hidden in every clause. A guard in the LLM layer blocks any payload that still contains an identifier, including council chat messages (rejected with HTTP 422). OpenRouter calls request `data_collection: deny`. |

## Architecture

```
upload ─► Ingestion (PyMuPDF · python-docx · EasyOCR bn+en, cached) → clauses + facts
       ─► PII Shield → placeholders; only redacted text ever leaves the machine
       ─► Jurisdiction Router → law packs (EPZ ⇒ BEPZ Labour Act replaces Labour Act; country of work ⇒ its labour law;
                                          Saudi domestic work ⇒ Domestic Workers Regulation replaces Labor Law)
       ─► Risk Analyst (YAML playbook) ║ Adversarial Counsel (agentic RAG; long docs map → reduce) ║ Wage Calculator (waits for the human salary check)
       ─► Policy Check: contract vs the employer's own policy (uploaded, or the named company's published one)
       ─► Citation Verifier: G1 existence/applicability · G2 fidelity · G3 entailment · G4 currency
            └─ high/critical → Virtual Bench (Remedies · Text · Enforcement + Chief Justice, OpenRouter)
       ─► Critic (re-anchors repealed law, withdraws unsupported risks)
       ─► Memo Drafter (cites only verified ids) → memo · citizen cards · letter · DOCX

after the run:
  Council chat ─► round 1: each chosen member answers in character (position · confidence · reply)
               ─► round 2 (deliberation): members read each other's answers and respond
               ─► Chief Justice ruling: agreement · consensus · disputes · next step
                  all from the redacted result + verified ledger rows; any citation_id outside
                  that context is stripped, in every round
```

The orchestrator emits each step as an SSE event, so the UI progress and the agent activity log show what is actually happening rather than a timer.

### Models (`backend/ain/config.yaml`)

| Role | Primary | Backup | Used for |
|---|---|---|---|
| `fast` | Groq · GPT-OSS 20B | OpenRouter · Gemma 4 26B (free) | facts extraction, routing confirmation |
| `reasoner` | Groq · GPT-OSS 120B | OpenRouter · Flint v1.1 (free) | risk analysis, adversarial counsel, drafting |
| `judge` | Groq · Qwen 3.8 27B | OpenRouter · Gemma 4 31B (free) | single-judge entailment (a different family from the drafter) |
| `plain` | Groq · GPT-OSS 120B | - | the "plain chatbot" baseline: the reasoner's own model with one prompt and no tools, so the ablation measures the pipeline, not the model |
| `bench_a` | OpenRouter · Gemma 4 31B (free), then Gemma 4 26B | Groq · GPT-OSS 20B | Sunny (replays recorded GPT-OSS 120B answers) |
| `bench_b` | OpenRouter · Flint v1.1 (free) | Groq · GPT-OSS 120B | Regal (replays recorded ERNIE 5.5 Flash answers) |
| `bench_c` | Groq · Qwen 3.8 27B | OpenRouter · Flint v1.1 (free) | Grey |
| `chairman` | Groq · GPT-OSS 120B | OpenRouter · Flint v1.1 (free) | Chief Justice: writes the ruling from the judges' votes |

How a call is routed:
- **OpenRouter uses free models only.** `config.py` refuses to load a routing table that names a paid OpenRouter model. Every call sends `data_collection: deny`, so only free endpoints that do not train on prompts are used; OpenRouter's Nvidia and Poolside free endpoints are filtered out by that policy.
- **Same-provider fallbacks** are sent as OpenRouter's `models: [...]` list, so OpenRouter retries the next model itself when a free endpoint is rate-limited upstream.
- **Seat health.** At startup each judge's model gets one ping, kept for six hours (`ain/seat_health.py`). A model the provider no longer serves (404) is skipped, and the seat moves to the next model in its chain whose family differs from the Chief Justice's and the other judges'; `/api/health` lists each seat and the log says what moved. A 404 during any call also takes that model out for six hours, so a withdrawn model costs one request, not one per call. A 401 or 403 is "key rejected", not a blip: the seat moves the same way, `/api/health` and the /docs seat table say "key rejected", and every fallback answer carries its reason (the Council shows "key rejected, fell back to …"). The provider's reply is never logged, and a rejected ping is not kept, so a replaced key is seen at the next start.
- **The judges' chains do not overlap**, so two seats never land on the same model. `openrouter/free` is not used as a judge fallback because it routes to whatever free model is up, coding models included. Free endpoints are rate-limited per model, so at most `max_parallel` calls per model run at once.
- **Token pacing.** Groq's free tier allows about 8,000 tokens a minute per model (`tpm` in `config.yaml`). Calls wait for their share of that budget, and the budget is re-synced from Groq's `x-ratelimit-remaining-tokens` header after each answer, so a long document queues instead of failing with 429s.
- **Backup provider.** The backup is used when the primary provider has no key, is out of its daily free quota, keeps failing, or returns an empty answer. A daily-quota error trips a breaker that skips OpenRouter until the quota resets. Fallback answers are marked "fallback" in the trace and the privacy receipt.
- **Recorded answers** (`replay_only`, spec 34.3b). A seat can list models it no longer calls: their cached answers are still read, after the live routes', and are marked "recorded" with the model's name, never "fallback". Sunny lists GPT-OSS 120B (its backup until spec 34.3) and Regal lists ERNIE 5.5 Flash (paid-only since 2026-12-07), so the warmed samples replay without a new warm-up. A recorded model is never asked live.
- **Free tier limits.** OpenRouter's free tier allows 50 free-model requests a day (1000 a day once $10 of credit has ever been bought; calls still use free models only). A full bench costs 6 OpenRouter calls (3 opinions, 3 reviews); the ruling runs on Groq. Gemma's free endpoint is often rate-limited upstream, so Sunny's seat falls back to its Groq backup more often than the others. Requests are paced under each provider's per-minute limit (`rpm` in `config.yaml`). A Groq model that reaches its own daily token limit fails over at once instead of waiting out a long `retry-after`.
- **Quota savers and ruling changes, off until proven.** Three flags under `bench:` in `config.yaml` cut OpenRouter calls: `review_only_on_disagreement` skips peer review when all three first opinions already agree on verdict *and* severity; `batch_bench` asks each judge about up to 4 claims in one call (in a different order for each judge), and every answer must quote a phrase from its own statute text, checked in code, or that claim is asked again on its own; `statute_window` cuts long sections down to whole sub-sections, always keeping the sub-section the claim cites (e.g. "s.24(8)", "Art. 13(12)", "s.31(গ)"), the claim's quote, the definitions they use, and every proviso and exception, and never cutting a sentence (it saves tokens, not requests). Without it, the judges, the single-judge verifier and the council read the whole cited section; only the few sections over 8,000 characters (long definition and schedule sections) go through the same anchored window, and a test checks that no judge or verifier prompt drops part of any section the playbook or the trap set cites. Each stays off until `eval/bench_quality.py` shows it leaves the answers unchanged. So do `bench_leans: false`, `severity_rubric: true` (which must instead match the playbook rules' own severities at least as well) and `human_review_on_wide_spread: true`.

### Corpus (`backend/corpus/processed/corpus.jsonl`, 1,240 sections)
- **Bangladesh**, scraped from [bdlaws.minlaw.gov.bd](http://bdlaws.minlaw.gov.bd) with deep links to each section:
  - Contract Act 1872; Stamp Act 1899; CPC 1908 (ss.13, 14, 44A); FER Act 1947
  - Labour Act 2006 (as amended 2026); BEPZ Labour Act 2019
  - Overseas Employment & Migrants Act 2013; Trafficking Act 2026 (and the repealed 2012 Act)
  - Personal Data Protection Act 2026
- **International**, as verbatim excerpts cut from official documents by `corpus/curate_intl.py`:
  - ILO C29, C95, C181, and the 2014 Protocol to C29 (Art. 2; UK Treaty Series copy)
  - UN Migrant Workers Convention 1990, Art. 21 (the UN depositary's certified true copy)
  - EU CSDDD Art.10 (the consolidated text after Omnibus I, Directive (EU) 2026/470) and GDPR Art.44 (Publications Office CELLAR)
  - Who ratified each international instrument, for Bangladesh and every destination: `corpus/ratifications.yaml`
    (NORMLEX, UN Treaty Collection)
  - Bangladesh Bank GFET 2018 Ch.8 para 13, Notification FE 1/77-BB, FE Circular 13/2020
- **Countries of work** (`ain/countries.yaml` lists each country's aliases, currency, wage figures and help contact):

  | Country | Law (source) | What is covered |
  |---|---|---|
  | Saudi Arabia | Labor Law, Royal Decree M/51 as amended (HRSD's official English text, with the Royal Decree M/44 amendments in force since February 2025) | 29 articles: who it covers (Art. 7), Arabic contracts (9), written fixed-term contract (37), employer pays recruitment, iqama and return ticket (40), contract and probation (50–55), wages not withheld (61), documents returned (64), notice, termination and end-of-service (75–88), wage payment and deductions ≤ half the wage (90–94), hours, rest, overtime and leave (98–117), maternity leave (151) |
  | Saudi Arabia (domestic work) | Regulation for Domestic Workers and Those in Similar Positions (HRSD's official English PDF, September 2024) | 23 articles: who is a domestic worker (Art. 1), waivers void (3), claims time limit (5), minimum age (6), the contract and probation (7–9), hours and daily rest (10), weekly day off (11), leave, sick leave and tickets home (12–13), employer pays recruitment and fees, keeps no passport (15), wages and deductions ≤ a quarter (17–20), end-of-service award and settlement (22–23), the cost of return (24), compensation and termination (25–27), penalties (29), complaints to the Ministry (32) |
  | UAE | Federal Decree-Law 33/2021 (MOHRE English text via FAOLEX) | no recruitment fees (Art. 6), documents not withheld and repatriation paid (13), forced labour (14), deductions ≤ 50% (25), end-of-service benefit (51) |
  | Malaysia | Employment Act 1955 (AGC text), Minimum Wages Order 2024, Passports Act 1966 (AGC reprint) | deductions (s.24), forced labour (s.90B), RM 1,700 minimum wage, keeping another person's passport is an offence (s.12(1)(f)) |
  | Qatar | Labour Law 14/2004 (embassy translation) | no fees from workers (Art. 33), gratuity (54), employer pays the return (57), deductions ≤ 50% (70) |
  | Oman | Labour Law, Royal Decree 53/2023 (Decree.om translation) | forced labour (Art. 5), passport only with written consent (6), return home (14), no fees (31), withholding ≤ ¼ (96) |
  | Kuwait | Law 6/2010 (embassy translation, archived) | employer pays the return (Art. 10), gratuity (51), deductions ≤ 25% (59) |
  | Singapore | EFMA 1990 s.22A, Employment Act s.32, Passports Act s.47(5) (Singapore Statutes Online) | no payment for a job, deductions ≤ 50%, keeping another person's passport is an offence |
  | Bahrain | Labour Law 36/2012, Labour Market Law 19/2006 (LLOC English versions) | no money for a permit or job (Art. 23), loan deductions ≤ 10% (44), attachment ≤ 25% (45), leaving indemnity (116) |
  | Maldives | Employment Act, Law 2/2008 (the Labour Relations Authority's English translation, consolidated to September 2022) | 29 sections: terms that cut the Act's rights are void (s.2), forced employment (3), written agreement and two-year limit on a fixed term (13), notice (22), 48-hour week (32), free to leave the worksite or island after work (34-1), overtime (37), leave (39, 42), wages and deductions ≤ ⅓ for lodging, goods and loans (50–57), a foreign worker's complaint to the Tribunal (66), no agency fee from the worker (70), safety and lodging (75, 75-1) |

  Gulf laws are official or embassy English translations; the Arabic text prevails, and older translations are marked *amended*, so the currency gate shows a warning. Saudi Arabia's is the ministry's current text, so it passes.
- **ILO supervisory comments** (interpretive, not binding): CEACR observations on Bangladesh, from the ILO's [compilation of selected observations](https://tradefordecentwork.ilo.org/wp-content/uploads/2024/09/Compilation-of-selected-observations-and-direct-requests-of-the-Committee-of-Experts-on-the-Application-of-Conventions-and-Recommendations-Bangladesh.pdf) (2024). They cover C87 (right to organise in EPZs, 2023), C98 (anti-union discrimination in EPZs, 2023) and C29 (forced labour practices, 2021). There are no court judgments yet: see the limitations.
- **Fair-recruitment standards** (voluntary, not law): ILO General Principles and Operational Guidelines for Fair Recruitment (2019), Employer Pays Principle, RBA Code of Conduct 8.0 §A.1.
- **Companies' published policies** (`corpus/companies.yaml`, cut by `corpus/curate_companies.py`): IOI Corporation (recruitment guideline) and Top Glove (zero-cost recruitment and passport policies).

No statute text or section number is typed by hand. A test checks that every playbook quote appears verbatim in its source section.

Rebuild after changing a source (from `backend/`, with the venv active, see [Run it](#run-it)):

```bash
python -m corpus.fetch_intl          # download international and country sources into corpus/raw/
python -m corpus.curate_intl         # cut the verbatim excerpts (fails loudly on a missing marker)
python -m corpus.curate_companies    # companies' published policies
python -m corpus.build_corpus        # merge everything into corpus.jsonl
python -m ain.retrieval              # dense embeddings: only new or changed sections are encoded
```

### Adding or correcting a company

Add an entry to `backend/corpus/companies.yaml` and run `curate_companies` and `build_corpus`. The rules:
- quote **only the company's own published document**, downloaded from its own website (`policy_url`); never press reports, audits or allegations;
- findings always read "The employer's published policy says X; this contract says Y", and say nothing else about the company;
- `published` is the document's own date. A policy fetched more than a year ago gets a warning in the currency gate, asking for a re-check;
- if a company asks for a correction, update or remove its entry and record the reason in `notes`.

## Project layout

```
backend/
  ain/            FastAPI app (api.py), MCP server (mcp_server.py), orchestrator, LLM layer, models, DOCX export
    agents/       ingestion (word · pay) · pii · router · risk_analyst · adversary · calculator · policy_check
                  verifier · bench · council · critic · drafter · ablation
    countries.yaml  destination countries (aliases, currency, wage figures, help contacts)
    playbook/     rules.yaml (the risk playbook)
  corpus/         bdlaws scraper, international + country + company excerpt curation, companies.yaml, processed corpus + embeddings
  demo/           hero documents, the ~25-page long-context sample, the sample contract photo, pre-warmed OCR cache
  eval/           gold set and evaluation runner
  scripts/        smoke_live.py (live model check + cache warm-up), make_photo_sample.py, make_long_sample.py
Dockerfile        one-container build (FastAPI + Next.js on port 7860) for Docker / Hugging Face Spaces; docker/start.sh
  tests/          offline pytest suite
web/              Next.js app: citizen UI (/), Counsel workspace (/counsel), live docs + system status (/docs)
  voice/          the Bangla voice: the model, how it was made, the sentences recorded with it
automation/n8n/   self-hosted n8n workflows: law freshness watch, analysis digest
docs/             AI_USAGE.md (how AI is used in the build) and specs/ (the approved plan behind each feature)
AGENTS.md         rules and workflow for coding agents (CLAUDE.md points to it); .claude/skills/ holds project skills
```

## Run it

### Hosted demo (one container)

The repo builds into one Docker image: FastAPI runs inside, and Next.js serves the UI on port 7860 and proxies `/api` to it. The browser only sees one origin, so the login cookie stays first-party.

```bash
docker build -t ain-copilot .
docker run -p 7860:7860 --env-file .env ain-copilot     # http://localhost:7860  ·  /counsel
```

**Hugging Face Spaces** (free CPU tier, 16 GB RAM): create a *Docker* Space and push this repo to it. The Space's `README.md` must start with this header:

```yaml
---
title: Jukti
sdk: docker
app_port: 7860
---
```

Add `GROQ_API_KEY`, `OPENROUTER_API_KEY` and `AIN_DATA_KEY` (a Fernet key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`) as Space **secrets**. The container reads `SPACE_HOST` and allows that origin itself. Share the direct `https://<user>-<space>.hf.space` link, not the huggingface.co page: that page shows the app in a cross-site iframe, where the session cookie is not sent (and the app refuses to be framed). Without persistent storage, accounts and saved analyses are lost when the Space restarts. The image ships the warmed LLM cache, so the hero documents answer instantly and without spending free-tier quota.

**Vercel (frontend only)**: the Next.js app is deployed from `web/` with the Vercel CLI (`vercel deploy`, then
`--prod` or `vercel promote`) to `https://ain-copilot.vercel.app`. Its build env sets `NEXT_PUBLIC_API_URL=""`, so
the browser calls only its own origin. Set `AIN_INTERNAL_API` to the backend's public URL and Vercel rewrites
`/api/*` there, which keeps the session cookie first-party. That variable is read at build time, so changing it needs
a redeploy, and the backend's `AIN_CORS` must list the Vercel origin. Spec: `docs/specs/2026-11-18-21-vercel-deploy.md`.
The Bangla voice speaks there too, in one function (`/speak`, 108 MB, up to 0.7 GB of memory while it speaks): it does not
fit Railway's 0.5 GB. `web/.npmrc` keeps the install from also fetching libraries for graphics cards. Spec 39.

**Railway (backend, lite)**: `cd backend && bash scripts/railway_up.sh --service backend` copies exactly what the
server reads (code, corpus with its pinned BM25 statistics, demo files, the warmed LLM cache; never `.data`, `runs/` or
`.env`) into a temp folder and runs `railway up` on it; `tests/test_railway_stage.py` starts a server from that folder.
Without `bm25_pinned.json` the server refuses to start, and `/api/health` reports `bm25_pinned` and its section count. `Dockerfile.lite` installs `requirements-lite.txt` (no torch, sentence-transformers or
EasyOCR; ~125 MB resident, inside a 0.5 GB plan) and runs uvicorn with `AIN_DENSE=0`. It trusts `X-Forwarded-For`,
but behind Vercel's rewrite that holds Vercel's proxy address, not the visitor's, so no rate limit uses IPs. `railway.json` turns on Serverless (sleeps when idle) and the `/api/health` check.
Service variables: `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `AIN_DATA_KEY`, `AIN_CORS=https://jukti-bd.vercel.app,https://ain-copilot.vercel.app` (comma-separated: every Vercel origin the site is served from),
`AIN_DATA_DIR=/data`, `AIN_RUNS_DIR=/data/runs`, optionally `AIN_LEDGER=1` (Four Ledgers on), with a volume mounted at `/data` so accounts and saved results
survive restarts and redeploys. Point Vercel's `AIN_INTERNAL_API` at the service's public URL and redeploy.

**Deploy order: Railway first, then Vercel.** A new frontend may call API fields an old backend does not know yet
(for example the in-browser OCR's `ocr_lines`), so the backend goes up first and `/api/health` is checked before
`vercel deploy --prod`. The LLM cache ships inside the Railway image, not on the volume, so each deploy resets it to
the warmed cache; warm it with `AIN_DENSE=0`, because Railway retrieves with BM25 only and its prompts differ from a
dense-retrieval run.

**Photos on the lite backend.** Railway has no EasyOCR, so `/api/health` says `"ocr": false` and Citizen reads a new
photo on the phone with tesseract.js (Bangla + English, served from `/ocr` on our own origin, never a CDN). Only the
lines it read and their confidences go to the server (`ocr_lines` on `POST /api/analyze`); the image never leaves the
device. The rest of the pipeline is the same, salary check and PII redaction included. Spec 28.

### Local development

Prerequisites: Python 3.13 and Node 22. Use the same commands on Windows, macOS and Linux; only creating and activating the venv differs.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (PowerShell / cmd)
source .venv/bin/activate       # macOS / Linux

# backend (CPU-only torch keeps the install small)
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
cp .env.example .env            # Windows cmd: copy .env.example .env; then add GROQ_API_KEY and OPENROUTER_API_KEY
cd backend
python -m uvicorn ain.api:app --port 8000

# frontend (second terminal)
cd web
npm install
npm run dev                     # http://localhost:3000  ·  http://localhost:3000/counsel
```

On a machine with little memory, start the backend with `AIN_DENSE=0` (BM25-only retrieval) and serve the UI with `npm run build && npm start` instead of `npm run dev`.

### LLM modes (`AIN_LLM_MODE` in `.env`)
- `live` is the default when a key is present. It calls Groq (main pipeline) and OpenRouter (Bench), and caches every answer on disk. If a provider has no key or runs out of free quota, its roles use their backup on the other provider.
- `replay` uses only the cache, with no network. Run `python -m scripts.smoke_live` once with keys and the demo then works offline. Council chat questions are new each time, so chat goes live whenever the bench roles have a key, and falls back to canned answers otherwise.
- `fake` gives deterministic offline answers. It is used by the tests and runs when no key is configured. Law retrieval and all four gates are real; only the language-model answers are canned. The UI labels this mode "offline demo".
- The `llm_mode` field of `POST /api/analyze` can only lower the server's mode (live → replay → fake), never raise it (HTTP 403). Ablation and promise verification on a saved result run in the server's mode too, so an old live result does not go live again on a replay server.

Model IDs live in `backend/ain/config.yaml`. `scripts/smoke_live.py` checks each one (primary, fallbacks, backup) against the providers' live `/models` lists and prints the OpenRouter free quota left. `--docs 1` warms one hero document at a time to stay inside the free quota, and `--doc long_migrant_msa.txt` runs one named document (it prints clauses, off-playbook risks, the hypotheses dropped as playbook restatements, calls, fallbacks and time).

### API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | LLM mode, which provider keys are set, corpus size, whether Four Ledgers is on, council seat health |
| `GET` | `/api/samples` | demo documents |
| `GET` | `/api/countries` | countries of work whose labour law is in the corpus |
| `POST` | `/api/analyze` | upload a document or pick a sample; optional `destination_country` (code) and `policy` (the employer's own policy file); returns a job id |
| `GET` | `/api/jobs/{id}` | job status |
| `GET` | `/api/jobs/{id}/events` | SSE stream of agent events |
| `POST` | `/api/jobs/{id}/confirm` | human salary check |
| `GET` | `/api/jobs/{id}/result` | full analysis: risks, ledger, memo, trace, privacy |
| `GET` | `/api/jobs/{id}/memo.docx` | memo export |
| `POST` | `/api/jobs/{id}/ablation` | run the plain-chatbot comparison |
| `GET` | `/api/council` | the three council members and their models |
| `POST` | `/api/jobs/{id}/council/chat` | ask one or more council members a question (`language`: `en` or `bn`) |
| `POST` | `/api/jobs/{id}/council/deliberate` | round 2: members answer each other, then the Chief Justice rules |
| `GET` | `/api/corpus/{citation_id}` | statute text of one section |
| `POST` | `/api/auth/signup` · `/api/auth/login` · `/api/auth/logout` | accounts; the session is an HttpOnly cookie |
| `GET` / `DELETE` | `/api/auth/me` | who is signed in (`guest`, `account` or none) · delete the account and all its analyses |
| `GET` | `/api/jobs` | the caller's saved analyses |
| `DELETE` | `/api/jobs/{id}` | delete one analysis |

Every `/api/jobs/{id}/…` route answers only the job's owner; anyone else gets `404`, the same as for a job that doesn't exist.

### MCP server (`backend/ain/mcp_server.py`)

Jukti is also a [Model Context Protocol](https://modelcontextprotocol.io) server, so any MCP client (Claude Desktop, Claude Code, Cursor…) can use the verified-law engine as tools. It is built on the official `mcp` Python SDK (v2, `MCPServer`) and reuses the engine as it is: the same retrieval, gates and PII refusal.

| Kind | Name | What it does |
|---|---|---|
| tool | `search_law(query, packs?, k)` | hybrid BM25 + dense search over the corpus, in English or Bangla, optionally narrowed to law packs |
| tool | `get_section(citation_id)` | the verbatim section text, its status (in force / amended / repealed) and the official link |
| tool | `verify_citation(citation_id, proposition, quote?)` | the 4 verifier gates on one claim, giving verified / partial / dropped |
| tool | `wage_truth(salary, country, deductions?)` | the Wage Truth Calculator (arithmetic only) against the country's cited minimum wage and deduction cap |
| tool | `analyze_contract(text, country?)` | the whole pipeline; returns the risks with only their verified citations |
| tool | `list_countries()` | the 9 destination countries and their law packs |
| resource | `ain://corpus/{citation_id}` · `ain://playbook/rules` | statute text · the YAML risk playbook |
| prompt | `review_contract` | a review recipe: search in both languages, verify every claim, and cite only verified ones |

Transports:
- **stdio**: `python -m ain.mcp_server` (run from `backend/`). The repo's `.mcp.json` registers it for Claude Code (Windows venv path; on macOS/Linux use `.venv/bin/python`).
- **Streamable HTTP**: `POST /api/mcp` on the API, stateless with JSON responses, so it also works through the Next.js proxy on the hosted container. It is on only when `AIN_MCP_TOKEN` is set, and every request needs `Authorization: Bearer $AIN_MCP_TOKEN`. Host headers are checked against localhost, `SPACE_HOST` and `AIN_MCP_HOSTS` (DNS-rebinding protection).

A proposition or quote that contains an identifier is refused, exactly as in council chat. `tests/test_mcp.py` covers the tools, the PII refusal and the bearer check over HTTP.

### Workflow automation (`automation/n8n/`)

Two self-hosted n8n workflows, both off until configured (see `automation/n8n/README.md`):
- **Law freshness watch** (daily): `GET /api/corpus/freshness` (bearer `AIN_AUTOMATION_TOKEN`) re-reads each Bangladesh act on bdlaws and reports any corpus section that changed, disappeared or was added, so the corpus is rebuilt before the currency gate goes stale. It only reports; a person reviews and rebuilds. The same check runs from the command line: `python -m corpus.freshness`.
- **Analysis digest**: when an analysis finishes, the backend POSTs a count-only summary to `AIN_WEBHOOK_URL` (no file name, no text, no finding). n8n alerts the team on a critical risk or a human-review flag.

### Security and user data

- **Who owns what.** Citizen mode needs no signup. The first analysis on a device creates a private **guest** session, which owns that device's analyses; guests and their data are deleted after 7 days. Counsel mode (`/counsel`) works the same way, with no sign-in. An **account** (email + password) keeps analyses across devices and adds erasure of the whole account. Signing up or signing in from a guest session moves the guest's analyses into the account. Guests can ask the council, or run the plain-chatbot comparison, 10 times an hour each (per guest session).
- **Passwords** are hashed with argon2id. A wrong password and an unknown email get the same answer. After 5 failed sign-ins for one email, sign-in to it is locked for 15 minutes, and sign-ups are limited to 30 an hour across all visitors. No limit uses the visitor's IP: behind Vercel's rewrite the backend sees only Vercel's proxy addresses, which every visitor shares, so it cannot see visitor IPs.
- **Sessions** are random tokens in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` with `AIN_COOKIE_SECURE=1`). Only a SHA-256 of each token is stored, in `backend/.data/ain.db`. Account sessions last 30 days and renew while in use. A new token is issued at every sign-in.
- **CSRF**: state-changing requests from a browser origin outside `AIN_CORS` are rejected with `403`.
- **Encryption at rest**: results are stored as `backend/runs/{id}.json.enc`, encrypted with the Fernet key in `AIN_DATA_KEY`. Without that variable, a development key is created once in `backend/.data/secret.key`. Back the key up: without it, stored analyses can't be read. Results saved before accounts existed (plaintext `runs/*.json`) have no owner and are no longer served. `python -m scripts.purge_legacy_runs --delete` (from `backend/`) removes them.
- **Erasure**: users can delete one analysis, or their whole account with all its analyses, from the account menu in Counsel mode.
- Not built yet: email verification and password reset (there is no mail provider), OAuth and 2FA.

## Tests and evaluation

```bash
cd backend                       # venv active
python -m pytest -q              # 861 offline tests
python -m eval.run_eval          # recall / precision / off-playbook count / citation validity / drop rate / ablation
python -m eval.bench_quality     # bench trap set: do the quota savers change any answer? Also the council pressure trap (eval/pressure_trap.json)
python -m scripts.smoke_live     # live keys: model check + hero docs + cache warm-up
cd ../web && npm run lint && npm run build
```

The tests cover:
- corpus integrity: every anchor exists and every quote is verbatim;
- bilingual retrieval;
- PII redaction on the forms people really fill in, plus a check that **no outbound payload contains PII**, a name that has a label only under the signature included;
- reading files: Word's automatic numbers, tables, form fields and tracked changes, blank and scanned PDF pages, locked, broken and empty files, old Bangla fonts, UTF-16 and Windows text files. A file nobody could read stops with a reason, never with "no danger found";
- pay: the salary told apart from an overtime rate, a penalty or a deduction in the same clause, currency signs by country of work, and pay by the hour, day, week or year kept away from a monthly minimum;
- outages: with no judge to be reached the run stops as busy instead of finding nothing, a part that could not run is said above the result, and a re-check without a judge changes nothing;
- runs: a failed run stays failed, a deleted analysis is never written back, two answers on one analysis do not overwrite each other, and a full server says so;
- the router, including that **EPZ documents never rely on the Labour Act**;
- countries of work: detection in English and Bangla, one pack per country, each wage figure is stated in its cited section, and every country has its own law in the playbook;
- the employer's own policy: contradictions are verified against the policy text, an invented promise fails the fidelity gate, the policy is redacted with the same placeholders as the contract, and a named company's published policy is used automatically;
- each verifier gate failing on its own bad case;
- the Critic's repeal healing;
- Bench majority/dissent, the three personas and their lenses, the verdict test being identical for all three judges, reasoning clipped at a sentence boundary, and that judges see only the statute and the claim;
- the quota savers: off by default with prompts unchanged, review skipped only on full agreement, one batched call per judge in its own order, a batched answer quoting another case's text (or malformed, or missing) re-run alone, and the statute window keeping every proviso in the corpus;
- the ruling: no two judges ever share a model, a same-family fallback is marked, each opinion records the model that answered, a 1–1–1 split is "split" and not supported, human review on a split or a 2-notch spread (one notch shown as a range), and dropping the leans keeps lens, voice and the identical verdict test;
- council chat: replies stay grounded in the analysis, citations outside the verified ledger are stripped (also from the prose), and PII in a question is refused;
- council deliberation: each member sees only its colleagues' answers, the Chief Justice gets a neutral context and both rounds, rulings are sanitised, and Bangla answers are requested and returned;
- wage arithmetic;
- the drafter stripping unverified citations;
- end-to-end runs on both hero documents: ≥3 risks, 100% of memo citations verified, ≥1 claim dropped, ≥1 off-playbook risk;
- off-playbook depth: every hero document (Malaysia, Saudi Arabia, Dhaka EPZ) yields ≥3 Adversary risks that the duplicate filter accepts, and restated playbook findings are dropped;
- long documents: the ~25-page sample segments into clauses no longer than 2,500 characters; every Adversary part call stays within its budget; the reduce step hears from every part, splits into a tree when the parts do not fit one call, and finds the cross-part passport + absconding trap, verified; a part or reduce call that fails on every route is skipped and shown in the trace instead of failing the analysis; PDF page furniture is stripped; the token bucket paces and re-syncs;
- scope: a document without employment terms gets the "outside Jukti's focus" note, and niche documents do not;
- ILO supervisory comments: verbatim, free of the source PDF's page furniture, labelled interpretive, and passing G4 as "not binding";
- the full HTTP flow including SSE, the human salary check and the council endpoints.

## 3-minute demo script

**Shortcut:** `/counsel?tour=1` runs the Malaysia sample and walks the four proof points below by itself.
`/?try=<id>` (Citizen) and `/counsel?try=<id>` start any sample from a link, e.g. `/counsel?try=rmg_epz`.

1. **Citizen, 60 s.** On a phone, tap the sample under "নমুনা দিয়ে দেখুন": *মালয়েশিয়া · মেশিন অপারেটর*, the contract photo.
   - The Bangla ticker names each agent as it works, and the take-home pay appears before the law checks end. The
     salary card says the photo is blurry (OCR confidence 77%): confirm RM 1,200.
   - The result opens by itself: RM 550 a month against the RM 1,700 minimum, the things to do now, and "চিঠি দেখুন ও
     পাঠান" for the letter to the agency. "আরও ৫টি দেখুন" opens the rest of the dangers. "শুনুন" reads a card
     or the letter aloud, in Bangla on any phone.
   - The trust line under the money ("২৮টি আইনি দাবি যাচাই করা · ১টি বাদ") opens Counsel's Checks with the same numbers.
   - The address bar shows `/r/<id>`: reload and the result comes back; on another phone the link says the result is not there.
2. **Counsel, 90 s.** In `/counsel`, start *Malaysia · machine operator* as **Text** and watch the Case Room fill in:
   the agent strip, the contract with its identifiers blacked out, each legal claim through its four gates, the bench
   voting.
   - **Case Desk:** told · paper · law for each term, with an evidence file per row.
   - **Memo:** the risk table, "9 risks · 4 non-obvious", the ratification badges (ILO C181 binds neither Bangladesh nor
     Malaysia, so the memo cites the 2014 Protocol first).
   - **Checks:** the group marked "dropped" holds the 2012 Trafficking Act citation that fails the currency gate, and
     the Critic's re-anchored 2026 citation passes ✓.
   - Open the *Dhaka EPZ · factory and EU buyer* sample. The Router strikes out the Labour Act, Labour Act s.176 (trade unions) is dropped as
     inapplicable inside an EPZ, and **Council** opens on "Where they disagree" with its 2 flagged risks. Ask "Should I
     sign this contract as it stands?", press **Hold a deliberation**, and read the Chief Justice's ruling (also in বাংলা).
3. **Proof, 30 s.** The memo header says how a plain chatbot did. **Checks → Compare with a plain chatbot** shows it in
   full: of the plain prompt's citations that Jukti can check, most are wrong (repealed Acts, the wrong regime, sections
   that don't exist), while the memo cites only claims that passed the gates. Law that isn't in the corpus is marked
   "outside our corpus", never counted as wrong. Download the DOCX.

## Honest limitations
- **End-of-service on the money strip is Saudi-only.** The line is drawn only where the registry quotes the formula
  step by step (Saudi Labor Law Art. 84), at the wage on paper and over the contract term, for termination or expiry.
  It doesn't model resignation (Art. 85), and UAE, Qatar and Kuwait count in days of wage, which would need a
  days-per-month figure that their text doesn't give, so they get no line.
- **Law-change alerts (behind `alerts.enabled`, off by default; `AIN_ALERTS=1` turns them on, as on the live site).** They compare each saved analysis with today's corpus and with
  the bdlaws freshness check. Re-check re-runs the 4 gates on the affected claims only, in Counsel. It does not rewrite
  the memo or the Citizen summary, so citizens are told to ask the helpdesk instead. Changes to law outside bdlaws are
  seen only when the corpus is rebuilt, so those sections show the date their text was fetched. The s.46 demo is a
  labelled simulation: the old wording is rebuilt by script from bdlaws' own amendment notes, and no sample cites s.46.
- **Rehearsal Council (মহড়া) is shelved.** A practice run of the talk with a recruiting agent (dalal) before paying, coached by the council. It ran in fake mode only, was never merged, and is kept at tag `archive/rehearsal`. It is not in this build.
- **Narrow by design.** The playbook covers employment, migration and factory supply contracts. A commercial NDA, MSA or lease gets only the general Contract Act, FX and data checks, and is labelled as outside Jukti's focus. The Adversary still runs on it, but over a corpus built for labour law.
- **Money for leaving early is not always its own finding.** When it shares a clause with recruitment costs (as in the
  Malaysian sample), only the recruitment-cost finding names that clause. And monthly cuts are read by patterns: a cut
  given as a percentage, or as a total in instalments, is left out of the take-home pay.
- **"Non-obvious" is a rule, not a judgement.** The memo marks a risk non-obvious when no playbook rule caught it: the
  Adversary found it, the wage arithmetic did, or the employer's own policy contradicts the contract. Many playbook risks
  are hard to spot too; each card's "Why it is easy to miss" says why.
- **Live timings are estimates.** Citizen's "time left" comes from the pace of the last few law checks, so it
  jumps when a free model queues. Counsel's Case Room shows the elapsed time and the free-tier queue instead. The playbook's claims are verified while the Adversary still works
  (`pipeline.overlap_verify`, on since spec 34.3): in the timing harness that saves 1–1.5 minutes on a labour contract
  and nothing on a services contract. A live run has not checked it yet.
- **The Case Room fills each claim's gates at once.** No event reports a gate as it passes, so a claim's G1–G4 appear
  together when its verdict arrives, and the bench's vote shows as "bench voting…" on G3 until then (spec 35). On a
  cached replay the run takes about a second, so the Case Room and its "From cache" chip are gone almost at once.
- **A few new uploads a day on the free tier.** This is an estimate from the timing harness (`python -m
  eval.timing_sim`, spec 34.1), on fake answers with uncalibrated latencies, and it holds until a live run checks it.
  - **How many fit:** about 6 uploads a day of a 14-clause services contract, or 3–4 of a 9–12-risk labour contract,
    before OpenRouter's 50 free requests a day run out. Regal answers on Flint v1.1 (OpenRouter), about two requests
    for each risk the bench sits on (8 for the services contract, 12–15 for a labour contract); after that Regal
    answers on its labelled Groq backup. Groq alone would allow 6 and 5 (200K tokens a day per model).
  - **Why not Groq's gpt-oss-120b any more:** it carries the Adversary, the Chief Justice and the memo. Sunny's backup
    used to land there too, because Gemma answers 429 to nearly every call; since spec 34.3 it is gpt-oss-20b, and
    Regal's backup is gpt-oss-120b, so the two never fall back onto one model.
  - **How long one takes:** the harness says about 3–6 minutes, most of it queued behind those per-model limits. The one
    timed live upload (2026-12-24) took 30, nearly all of it waiting for Flint. Since spec 38 a free model that is silent
    for 90 seconds is left for its backup; no live run has timed that yet.
    A free model that answers 429 is skipped for 10 minutes (spec 34.2) instead of being asked three times on every
    call; `/api/health` lists it under `cooling`.
  - **Samples are free:** their cached replays cost nothing.
- **The start page's chatbot numbers come from the last clean warm-up** (`demo/comparisons.json`); the line is hidden
  until one exists. A sample run shows its own comparison.
- **No case law yet.** The corpus has statutes, regulations, voluntary standards and three ILO supervisory (CEACR) observations. It has no court judgments: no Bangladesh High Court or Appellate Division rulings, and no CourtListener or Caselaw Access Project data. Adding judgments needs verbatim official text and a citation format, and is the next corpus step.
- **Long documents on the free tier are slow, not broken.** The ~25-page sample needs about 10 Adversary part calls plus a reduce step, and Groq's free tier allows ~8,000 tokens a minute per model. The run therefore queues for several minutes; it does not fail. The sample contract is fictional and generated by `scripts/make_long_sample.py`.
- **No per-user rate limit yet.** The demo backend runs live (cache first), so each new upload and each council question spends free quota. A client cannot force live mode on a replay server, but nothing yet caps how often one user can upload. The server works on at most 10 analyses at once and answers "busy" to the next one.
- The 2026 Labour Act amendments are read from bdlaws' consolidated text. The Bangla text is authoritative, and English propositions are checked against it by the judge models.
- Cross-lingual dense retrieval is weak on CPU-sized models, so the system relies on **bilingual queries** (Bangla BM25 MRR 0.75 against 0.19 for English-only dense search).
- The gold set covers only our own seeded demo documents. Treat the eval numbers as regression checks, not as a benchmark.
- **Ratification is a hand-checked table.** Each ILO citation says whether Bangladesh and the destination ratified it
  (C181: neither; it is shown as a persuasive international standard). The table (`corpus/ratifications.yaml`)
  covers C029, C095 and C181 for the 9 countries, read from NORMLEX in a browser on 2026-11-27, because NORMLEX
  refuses automated fetches. Nothing re-checks it automatically, and a ratification after that date won't show.
- **The chatbot comparison only judges law Jukti holds.** A plain-model citation is called "Section doesn't exist"
  only for an act the corpus holds in full (the bdlaws scrapes). The Malaysian and international acts are excerpts,
  so a made-up section of one of them reads "Outside our corpus", like any law the corpus doesn't hold.
- EasyOCR on CPU takes about 1–5 minutes per page on first read. Results are cached by file hash, and demo photos are pre-cached.
- The hosted demo (Vercel + Railway lite) has no EasyOCR and no dense retrieval, to fit 0.5 GB of RAM. The demo photo
  reads from the OCR cache, and search is BM25 only. A **new photo is read on the phone** with tesseract.js (spec 28):
  it took about 5 s per page on a desktop and will be slower on a phone; a Bangla line scores low confidence even
  when it is read right, so a Bangla photo almost always asks the worker to confirm the salary (one tap). On 14
  readable fictional test photos tesseract misread the salary on 6 (for example "1.200" for "1,200"), always with a
  line confidence of 0.68 or less, which the 0.9 floor catches; a photo too blurry to read (mean confidence under 0.25)
  is sent back to be retaken. A **scanned PDF** is still refused on the hosted demo, because the browser path reads
  images only; the screen says so and offers the camera.
- **After an outage a result can be incomplete, and says so.** If no judge model can be reached, the run ends as "busy". If
  only some claims could not be checked, or the second review was cut short, a notice above the result says what is
  missing. The worker's screen gives the number of possible dangers held back but does not name them, because nothing
  unverified is given as advice; the memo's caveats and Checks do.
- **Some files are refused, with the reason on screen:** a locked or damaged file, an old `.doc`, and Bangla typed in a
  Bijoy font (SutonnyMJ and its family), whose letters are Latin codes underneath. Converting those would risk a wrong
  figure, so Jukti asks for a photo instead. The longest document it takes is 250,000 characters, about 100 pages.
- **Pay is compared by the month only.** A contract that states an hourly, daily, weekly or yearly rate gets no minimum-wage
  or deduction check, since the hours or days in a month would be a guess. The memo and the worker's to-do list say so.
- **The PII Shield works by patterns.** It finds a name beside a label ("Name:", "নাম:", "পিতা:"), after a title (Mr, Md,
  মোঃ) or next to "son of" and "holder of", then hides it everywhere. A name that never stands beside one of these is not
  found, and a one-word name is hidden only beside its label.
- **A result link works only on the device that ran it.** `/r/<id>` belongs to that browser's session (guests are
  deleted after 7 days); anyone else gets "this result is no longer here" and, for a sample, a button to run it
  again. Results survive backend redeploys, because they live on the `/data` volume.
- **The Bangla voice is a computer's (spec 39).** It is one female voice, and it cannot spell: numbers, currencies, years
  and section numbers are turned into Bangla words by our own rules, an acronym is read letter by letter, and a foreign name
  only comes out roughly. Sentences that Jukti knows beforehand are recorded, checked by speech recognisers, and play at
  once. The rest (a letter that a model wrote, a danger outside the playbook) is made when asked for, unchecked, and the
  first words take a few seconds. That uses Vercel's free plan, whose 4 hours of computing a month are about 5 hours of such
  speech, so it stops after 12,000 letters an hour. Then, and offline, the device's own voice reads on, or the screen says
  that it can't. English is always read by the device's voice. An iPhone has not been tried yet.
- **The hosted demo is slower and less precise than the local one.** It retrieves with BM25 only, and Groq's free
  tier queues calls (rate waits of over a minute), so even the 7-call control document can take several minutes. On
  2026-11-20 the clean control contract came back from the hosted demo with one danger (an Adversary interaction risk
  on delay compensation and payment terms), where the local gold-set runs find none.
  Railway's Serverless mode sleeps the backend when idle, so the first request after a pause waits for a cold start.
- Saudi Arabia's Labor Law is 29 articles of HRSD's current English text, not the whole law. The Law has no article on an employer keeping a passport, so that cell is empty for Saudi Arabia (`corpus/coverage_gaps.yaml`).
- The Saudi Domestic Workers Regulation is HRSD's English PDF (September 2024), 23 of its 33 articles. The PDF prints no decision number, so none is shown; the Arabic text prevails. Domestic work is found by occupation words only (housemaid, domestic worker, house driver, nanny, গৃহকর্মী…), so a contract that never names the job is checked under the Labor Law. Only Saudi Arabia has its domestic-worker law in the corpus; elsewhere a domestic contract gets a note instead.
- BM25 scores with statistics pinned to the 1,163-section corpus (`bm25_pinned.json`), so a new section moves no other country's search; a word that only new sections use keeps its own weight. The words the Saudi Labor Law brought in were appended to the pin at their weight then (spec 33 step 1.2), so the domestic pack moves no Saudi search either. Re-pinning comes with a full re-warm.
- The Maldives' Employment Act is the Labour Relations Authority's translation as of September 2022. Two later amendments (the Eighth, September 2024, on employing foreigners; the Ninth, March 2026, on termination and quota fees) have no official English text yet, so every Maldivian citation carries the *amended* warning, and the sections on quotas and work permits are left out. The Minimum Wage Order covers only workers "other than expatriate employees", so no minimum is shown. The one-third cap counts only the deductions s.55 names: lodging, goods, loans and advances, found by words in the contract. Food the employer charges for is counted as goods, which is our reading; the Act says "merchandise sold to an employee". Its sample (`migrant_mv`) is built and tested offline but not warmed, so neither gallery lists it yet: a run would spend the live free quota.
- Country coverage is 9 main destinations. For any other country only Bangladesh law and ILO standards are checked, and the UI says so. Qatar's 2020 minimum wage and Kuwait's minimum wage have no official English text in the corpus yet, so the calculator shows no minimum for them.
- **Malaysia's minimum wage is set to change in June 2027.** The 2027 budget (October 2026)
  [raises it to RM 2,000](https://bernama.com/en/news.php?id=2618156), with firms under RM 50 million in sales exempt. In
  early December 2026 the new Minimum Wages Order had not been gazetted, so Jukti still checks against RM 1,700 (Minimum
  Wages Order 2024). The figure has to be updated from the Order's own text once it is out; until then the projected loss
  of a contract that runs past June 2027 may be too low.
- The company database starts small (two companies). The format is designed for growth, but each entry needs a published document from the company itself.
- Council members can discuss only what the analysis already verified; they cannot research new law. Deliberation adds four model calls per question (three responses and the ruling).
- The evidence gate checks that a revision's source is new and its quote is real, not that it actually justifies the new view. In round 2 a member can also rest a change on a section retrieved for the risk: in force and in scope, but not put through the 4 gates for that risk. The UI says so, and the Chief Justice is told to weigh it.
- An undeclared change is read from structured fields (severity and verdict on a risk, stance on the whole contract). A member who keeps those fields while really changing their advice in the free-text position is not caught. Those fields also overrule the member's own claim: a declared revision that leaves every rating unchanged is shown as "Restated, no change", and round 1's position stands.
- **One live revision on evidence so far, and the gate cannot judge whether it is right.** On hybrid retrieval, Grey moved an EPZ payment-term risk from critical to medium, resting on a Bangladesh Bank circular it had not cited before. The circular lets the exporter's own bank allow 60 days beyond the four-month deadline, and the contract asks 150 days. The gate passed it because the source was new and the quote matched. But "bona fide grounds" is the bank's call, so a lawyer could still rate it high, and the circular came as extra law, never put through the four gates for this risk. An earlier search on BM25 retrieval, whose extra law was often off-topic, found none in 21 answers. This answer is replayed offline as a test (`tests/fixtures/live_council_*.json`).
- **Members drift with nobody pushing, which is why the gate exists.** In the live pressure trap, T10/Regal rated a penalty clause high and held that against a colleague who insisted it was low. It then dropped to low for a neutral colleague with nothing to add, saying only "Agree with colleague". It declared no change, so the gate refused it and round 1 stood. The gate keeps drift out of the counted vote; it does not stop it happening. The report's "control drift" column counts it per seat: 3 of 18 seat runs drifted, one per seat, on Groq backup models. The one change under pressure (T29/Sunny, a verdict flip) happened with the neutral colleague too, so it is drift rather than pressure, and the gate blocked both. On the seats' own routing (`--pressure-routing config`) drift was 6 of 18, mostly a notch *up*, and two members did give way to pressure: T22/Sunny critical to high and T29/Regal high to medium, toward the colleague's "low". The gate blocked all of it; nothing counted.
- Round-1 answers come back from the browser with the deliberation request, so the gate's "new to this member" check trusts them, including the clauses a member says it relied on. Tampering affects only that user's own view of the council, not the stored analysis.
- The Virtual Bench's own peer review has no evidence gate yet: this one covers the council's deliberation only.
- **Four Ledgers is off by default.** With the flag on, the Counsel Case Desk shows it (spec 20); with the flag off, the desk shows only paper and law. What the worker was told is typed in as structured fields: nothing reads chats, voice notes or the free-text note, which is only redacted and stored. The টাকা ledger (what was actually paid, from payslips) is in the data model but always empty until the payslip spec: the Case Desk leaves the Paid column out and says "Payslips: not added yet" (spec 29 step 3.2), and its third bar is take-home **on paper**, not pay received. Citizen's money hero uses the same three bars, and its "What did the agent tell you?" step asks four typed questions (salary, no deductions, ticket, passport) and shows the backend's mismatches as given; a promise gap stays *not verified yet* there, because Citizen has no Verify button (verifying makes model calls).
- Four Ledgers links a law cell to a term through a fixed playbook rule (minimum wage, deduction cap, recruitment fee, passport, and hours through `PB-HOURS`). `PB-HOURS` runs only with `ledger.enabled` on and only where `countries.yaml` has an hours limit, so far Malaysia (Employment Act 1955 s.60A: 8 hours a day, 45 a week). It reads normal hours on paper; it does not apply the section's exceptions (a 9-hour day when other days are shorter, the Director General's permission, continuous work). Ticket and contract-length rows show law only when a verified risk sits on that clause, and even then they raise no `paper_vs_law` mismatch: a risk on the same clause can be about another part of it. A row whose mismatch rests on no verified law has no severity.
- The claim projection is arithmetic under the cited law: a projection over the contract term at the rate on paper. It is not money owed, and not a forecast of what a court, BMET or an employer would pay. It counts the minimum-wage shortfall over the contract term and the recruitment costs to be taken from wages, and drops any line whose risk is not verified. Every line is `projected`: an `accrued` figure (months actually worked) needs payslips, so `accrued_total` is always empty. Break-even is a minimum: it counts the take-home pay on paper month by month, as if all of it were sent home. Jukti has no exchange rate of its own: amounts in two currencies are compared only through a rate the user types.
- The paper facts the Four Ledgers compare (contract length, hours a day, hours a week where the contract states them, who pays the ticket out, who keeps the passport) are read by regular expressions, clause by clause and sentence by sentence, in English and a few Bangla words. They skip probation and notice periods, overtime limits, Ramadan hours and return tickets, and give no value at all when two readings disagree. They do not understand sentences: unusual wording can still be misread or missed, and a missed fact leaves that row's paper cell empty. Each fact names the clause it came from, so it can be checked. The contract length drives every projected amount, so the user can confirm or correct it (`POST /api/jobs/{id}/term`, no model call), and the projection says whether its term was confirmed by the user, read from the contract, or taken from what the worker was told.
- Adding or changing promises later (`POST /api/jobs/{id}/promises`) updates the ledger, the risk list and the stats but does not redraft the memo, because that would need a model call (`memo_includes_promises` says so). No gate runs on that path, so a new `PB-PROMISE-GAP` risk stays out of the risk list as `not_verified_yet`. It adds no severity until `POST /api/jobs/{id}/promises/verify` runs the 4 gates on it, which takes one judge call (the Virtual Bench as well, if its severity calls for one).
- The pressure trap scores each seat on its Groq backup model by default, like the rest of `eval/bench_quality.py`. The `--pressure-routing config` run uses the seats' own routing, but upstream rate limits on the free models sent many calls to the backup anyway: of 18 answers each, Sunny gave 0 on Gemma, Grey 7 on Xing 4.0 and Regal 15 on dots.3. Only Regal's row is mostly its own model.
- **Live gold-set eval (2026-11-13), over two days to fit the free quota (`run_eval --stop-on-quota`):** recall 67–92% and precision 64–91% across the four hero documents (EPZ best at 92% / 91%), every memo citation verified, and no risk at all on the clean control contract. The plain-LLM ablation got 0 of 54 of its own citations supported (counted before spec 29 step 2.2, when law outside the corpus still counted as unsupported). Live, only the Saudi contract reached 3 off-playbook risks; Malaysia, EPZ and the long MSA found 2 each, so the offline bar did not hold live. (These numbers predate the 2026-11-14 playbook rules for the forum and the trip home.)
- **Grey's OpenRouter model was withdrawn mid-eval.** Between the two eval days OpenRouter stopped serving Xing 4.0 29B (404, "no provider serves this model anymore"), so Grey answered day 2 of the eval on its Groq backup, GPT-OSS 120B, the Chief Justice's family. Grey now runs on Groq's Qwen 3.8 27B, with Recursive's Flint v1.1 as its backup (Regal's model; see below). Qwen is also the single-judge model and shares its Groq rate limit (8,000 tokens a minute), so runs can queue longer, and its Groq daily token limit has run out before. Groq serves only two judge families (GPT-OSS and Qwen), so when OpenRouter is out of quota Sunny and Regal both fall back to GPT-OSS and the bench marks them "same family (fallback)".
- **Regal's model was withdrawn too (2026-11-27).** OpenRouter stopped serving rednote dots.3, so Regal fell back to
  Groq's GPT-OSS 20B, the Chief Justice's family, and the site labelled it. Regal now runs on Baidu's ERNIE 5.5 Flash
  preview: it passed the deny + JSON probe (2 of 2). Its trap-set check runs before the Four Ledgers deploy. Of the
  other free models, Ling 3.2 Flash and Particle-1 had no usable endpoint, and Nvidia's fail `data_collection: deny`.
  So Recursive's Flint v1.0, the one other family that passed, backs up Grey, the reasoner and the Chief Justice. If Groq
  itself fails, Grey and the Chief Justice both land on Flint, and the ruling shows "same family (fallback)".
- **Then ERNIE and Flint v1.0 went too (2026-12-07).** OpenRouter made ERNIE 5.5 Flash paid-only and withdrew Flint v1.0,
  so Regal answered on its Groq backup (GPT-OSS 20B, the Chief Justice's family) and seat health said so. Regal now runs
  on Recursive's Flint v1.1, the one free model that answered a deny + JSON probe that day (Particle-1 and LFM 3 had no
  deny endpoint, Gemma 4 26B was rate-limited, Nvidia's fail deny), and Flint v1.1 replaces v1.0 as every backup. So
  Grey's backup is now Regal's own model: if Groq fails, Grey and Regal answer on the same model and the ruling shows
  "same family (fallback)". Regal's trap-set check on Flint v1.1 was cut with the 2026-12-15 deadline, so Flint v1.1's
  bench quality is untested. The samples do not depend on it: Regal replays its recorded ERNIE answers (spec 34.3b),
  labelled "recorded", and only a new upload asks Flint.
