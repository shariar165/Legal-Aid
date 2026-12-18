"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, type Destination, type Health, type Sample, type SampleComparison } from "@/lib/api";
import { AccountMenu } from "./Account";
import { ERRORS, errorCodeOf, errorDetail } from "@/lib/errors";
import { grouped, scenarios, type Scenario } from "@/lib/samples";
import { Icon, type IconName } from "@/components/shared/Icons";
import styles from "./counsel.module.css";
import { Logo } from "@/components/brand/Logo";
import { ThemeToggle } from "@/components/shared/ThemeToggle";

const TRUST: { icon: IconName; text: string }[] = [
  { icon: "shieldCheck", text: "Every citation checked against the statute book" },
  { icon: "lock", text: "Personal details hidden before any AI sees the text" },
  { icon: "users", text: "Reviewed by a council of three AI models" },
];

const STEPS = [
  { title: "Upload", text: "A PDF, Word file, text or a phone photo of the contract." },
  { title: "Verified analysis", text: "Agents find the risks; four checks prove the law behind each one." },
  { title: "Memo & council", text: "Download the memo, or question the council about any risk." },
];

const TOUR_SAMPLE = "migrant_text";

export function CounselStart() {
  const router = useRouter();
  const [health, setHealth] = useState<Health | null>(null);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [countries, setCountries] = useState<Destination[]>([]);
  const [country, setCountry] = useState("");
  const [policy, setPolicy] = useState<File | null>(null);
  const policyInput = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<{ text: string; detail: string | null } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    Promise.all([api.health(), api.samples()])
      .then(([h, s]) => {
        setHealth(h);
        setSamples(s);
        const q = new URLSearchParams(location.search);
        // spec 29 step 8.2: /counsel?tour=1 runs the Malaysia sample and walks a judge through it
        if (q.get("tour") === "1" && s.some((x) => x.id === TOUR_SAMPLE)) {
          setBusy(TOUR_SAMPLE);
          api
            .analyzeSample(TOUR_SAMPLE)
            .then((job) => router.push(`/counsel/${job.job_id}?tour=1`))
            .catch(() => setBusy(null)); // the start page stays, with its samples
        } else if (q.get("try") && s.some((x) => x.id === q.get("try") && x.surfaces.includes("counsel"))) {
          // spec 33 step 0.3: /counsel?try=<id> starts a sample from a link; an unknown id leaves the start page
          const id = q.get("try")!;
          setBusy(id);
          api
            .analyzeSample(id)
            .then((job) => router.push(`/counsel/${job.job_id}`))
            .catch(() => setBusy(null));
        }
      })
      .catch(() => setError({ text: "The analysis server is not reachable at the configured address. Start the backend and reload.", detail: null }));
    api
      .countries()
      .then(setCountries)
      .catch(() => {}); // without the list the document alone decides the country
  }, [router]);

  const go = async (run: () => Promise<{ job_id: string }>, key: string) => {
    setBusy(key);
    setError(null);
    try {
      const job = await run();
      router.push(`/counsel/${job.job_id}`);
    } catch (e) {
      // the message says what to do (spec 29 step 1.4); the server's own words go under Details
      const code = errorCodeOf(e);
      const copy = ERRORS[code];
      setError({ text: `${copy.title.en}. ${copy.body.en}`, detail: errorDetail((e as Error).message, code) });
      setBusy(null);
    }
  };

  const upload = (f: File | undefined) => {
    if (f && !busy) void go(() => api.analyzeFile(f, country || null, policy), "upload");
  };

  return (
    <div className={styles.page}>
      <header className={styles.topbar}>
        <div className={styles.topRow}>
          <Link href="/" className={styles.brand} aria-label="যুক্তি · Jukti Counsel, back to the Citizen app">
            <Logo size={36} className={styles.brandMark} />
            <span className={styles.brandText}>
              যুক্তি · Jukti <span>Counsel</span>
            </span>
          </Link>
          {health && health.llm_mode !== "live" && (
            <span className={styles.chip} data-tone="warn" title="No AI provider key is set, so answers come from saved or offline responses">
              {health.llm_mode === "fake" ? "Offline demo" : "Replay"}
            </span>
          )}
          <div className={styles.actions}>
            {/* hidden on a phone, where it pushed the header past the screen: the brand link also goes to Citizen */}
            <Link href="/" className={`${styles.quietBtn} ${styles.hideSm}`}>
              Citizen app
            </Link>
            <ThemeToggle className={styles.themeBtn} />
            <AccountMenu />
          </div>
        </div>
      </header>

      <main>
        {/* the forest band under the bar (spec 26); the dropzone card below overlaps its lower edge */}
        <div className={styles.heroBand}>
          <section className={styles.hero}>
            <p className={styles.kicker}>Counsel mode · Bangladesh &amp; migrant labour law</p>
            <h1 className={styles.heroTitle}>Review a contract for legal risk, with every citation verified.</h1>
            <p className={styles.heroLead}>
              Get a plain-language risk memo where each finding is backed by a statute we have checked, then discuss it with a council of three AI
              reviewers.
            </p>
            <ul className={styles.trust}>
              {TRUST.map((t) => (
                <li key={t.text}>
                  <Icon name={t.icon} size={18} />
                  {t.text}
                </li>
              ))}
            </ul>
          </section>
        </div>

        <div className={styles.startMain}>
          {error && (
            <div className={styles.errorBox} role="alert">
              <Icon name="alert" size={16} />
              <div>
                <p>{error.text}</p>
                {error.detail && (
                  <details className={styles.errorDetails}>
                    <summary>Details</summary>
                    <p>{error.detail}</p>
                  </details>
                )}
              </div>
            </div>
          )}

          <button
            type="button"
            className={styles.dropzone}
            data-dragging={dragging}
            disabled={!!busy}
            onClick={() => input.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              upload(e.dataTransfer.files?.[0]);
            }}
          >
            <span className={styles.dropIcon}>
              <Icon name="upload" size={26} />
            </span>
            <span className={styles.dropTitle}>{busy === "upload" ? "Uploading…" : dragging ? "Drop to upload" : "Drop a contract here, or browse"}</span>
            <span className={styles.dropSub}>PDF, Word, plain text or a phone photo · names and ID numbers are hidden before any AI sees it</span>
            <span className={styles.secondaryBtn} aria-hidden="true">
              <Icon name="file" size={15} />
              Choose file
            </span>
          </button>
          <input
            ref={input}
            type="file"
            hidden
            accept=".pdf,.docx,.txt,image/*"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              upload(f);
            }}
          />

          <div className={styles.countryRow}>
            <span>Employer&apos;s own policy</span>
            {policy ? (
              <>
                <span className={styles.chip}>
                  <Icon name="file" size={13} />
                  {policy.name}
                </span>
                <button type="button" className={styles.quietBtn} onClick={() => setPolicy(null)}>
                  Remove
                </button>
              </>
            ) : (
              <button type="button" className={styles.secondaryBtn} onClick={() => policyInput.current?.click()} disabled={!!busy}>
                <Icon name="plus" size={15} />
                Add a policy or handbook (optional)
              </button>
            )}
            <input
              ref={policyInput}
              type="file"
              hidden
              accept=".pdf,.docx,.txt,image/*"
              onChange={(e) => {
                setPolicy(e.target.files?.[0] ?? null);
                e.target.value = "";
              }}
            />
          </div>

          {countries.length > 0 && (
            <label className={styles.countryRow}>
              <span>Country of work</span>
              <select className={styles.countrySelect} value={country} onChange={(e) => setCountry(e.target.value)}>
                <option value="">Detect from the document</option>
                {countries.map((c) => (
                  <option key={c.code} value={c.code ?? ""}>
                    {c.name.en} · {c.law}
                  </option>
                ))}
              </select>
            </label>
          )}

          {samples.length > 0 && (
            <section aria-labelledby="samples-title">
              <div className={styles.sectionHead}>
                <h2 id="samples-title" className={styles.sectionTitle}>
                  Or try a sample contract
                </h2>
                <span className={styles.sectionMeta}>Real-world patterns, no personal data</span>
              </div>
              <ProofLine samples={samples} />
              {grouped(scenarios(samples, "counsel")).map((g) => (
                <div key={g.id} className={styles.sampleGroup}>
                  <h3 id={`samples-${g.id}`} className={styles.sampleGroupHead}>
                    <Icon name={g.icon} size={16} />
                    {g.name.en}
                  </h3>
                  <table className={styles.sampleTable} aria-labelledby={`samples-${g.id}`}>
                    {/* fixed widths, so the columns line up from one group's table to the next */}
                    <colgroup>
                      <col className={styles.colSample} />
                      <col className={styles.colLaw} />
                      <col className={styles.colInput} />
                      <col />
                      <col className={styles.colAct} />
                    </colgroup>
                    <thead>
                      <tr>
                        <th scope="col">Sample</th>
                        <th scope="col">Law</th>
                        <th scope="col">Input</th>
                        <th scope="col">What it proves</th>
                        <th scope="col">
                          <span className={styles.srOnly}>Analyse</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {g.scenarios.map((sc) => (
                        <SampleRow key={sc.id} sc={sc} countries={countries} busy={busy} run={(id) => go(() => api.analyzeSample(id), id)} />
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </section>
          )}

          <section aria-labelledby="how-title">
            <h2 id="how-title" className={styles.sectionTitle}>
              How it works
            </h2>
            <ol className={styles.howSteps}>
              {STEPS.map((s, i) => (
                <li key={s.title}>
                  <span className={styles.howNum}>{i + 1}</span>
                  <b>{s.title}</b>
                  <span>{s.text}</span>
                </li>
              ))}
            </ol>
          </section>
        </div>
      </main>
    </div>
  );
}

const inputOf = (s: Sample) => (s.kind === "image" ? "Phone photo" : s.with_policy ? "Contract + policy" : "Document");

/* spec 33 step 0.3: one row per scenario; a scenario's variants (photo / text, + policy) are buttons in Input */
function SampleRow({ sc, countries, busy, run }: { sc: Scenario; countries: Destination[]; busy: string | null; run: (id: string) => void }) {
  const p = sc.primary;
  const dest = countries.find((c) => c.code === p.country);
  return (
    <tr>
      <th scope="row" data-label="Sample">
        <span className={styles.sampleTitle}>{p.title.en}</span>
        <span className={styles.sampleBn} lang="bn">
          {p.title.bn}
        </span>
      </th>
      <td data-label="Law">
        {dest ? (
          <>
            {dest.name.en}
            {/* a sample that proves a regime switch names its own act, not the country's general law */}
            <span className={styles.sampleLaw}>{p.law?.en ?? dest.law}</span>
          </>
        ) : p.country === "BD" ? (
          <>
            Bangladesh
            {p.law && <span className={styles.sampleLaw}>{p.law.en}</span>}
          </>
        ) : (
          p.country
        )}
      </td>
      <td data-label="Input">
        {sc.entries.length > 1 ? (
          <span className={styles.sampleVariants}>
            {sc.entries.map((e) => (
              <button
                key={e.id}
                type="button"
                className={styles.variantBtn}
                data-sample={e.id}
                disabled={!!busy}
                aria-label={`Analyse ${p.title.en}: ${e.variant?.en ?? inputOf(e)}`}
                onClick={() => run(e.id)}
              >
                <Icon name={e.kind === "image" ? "camera" : "file"} size={13} />
                {busy === e.id ? "Starting…" : e.variant?.en ?? inputOf(e)}
              </button>
            ))}
          </span>
        ) : (
          inputOf(p)
        )}
      </td>
      <td data-label="What it proves" className={styles.sampleProves}>
        {p.proves.en}
      </td>
      <td className={styles.sampleAct}>
        <button type="button" className={styles.secondaryBtn} data-sample={p.id} disabled={!!busy} onClick={() => run(p.id)}>
          {busy === p.id ? "Starting…" : "Analyse"}
          <Icon name="arrowRight" size={15} />
        </button>
      </td>
    </tr>
  );
}

/* spec 29 step 5.4: the strongest proof up front, summed over the samples' warmed comparisons; hidden until one exists */
function ProofLine({ samples }: { samples: Sample[] }) {
  const done = samples.map((s) => s.comparison).filter((c): c is SampleComparison => !!c);
  if (!done.length) return null;
  const sum = (k: keyof SampleComparison) => done.reduce((n, c) => n + c[k], 0);
  return (
    <p className={styles.proofLine}>
      <Icon name="scale" size={16} />
      <span>
        On {done.length === samples.length ? "these samples" : `${done.length} of these samples`}, a plain chatbot got{" "}
        <b>
          {sum("supported")} of {sum("checkable")}
        </b>{" "}
        checkable citations right. Jukti verified {sum("ain_verified")} of {sum("ain_citations")} legal claims, and its memo cites only those.
      </span>
    </p>
  );
}
