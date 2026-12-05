"use client";

import { useEffect, useState } from "react";
import { api, type Sample, type SampleGroup } from "@/lib/api";
import { STRINGS, formatNumber, type L10n, type Lang } from "@/lib/citizen/i18n";
import { grouped, scenarios, type Scenario } from "@/lib/samples";
import { Icon } from "@/components/shared/Icons";
import { useScreenFocus } from "./useScreenFocus";
import styles from "./citizen.module.css";

const T = STRINGS.samples;

interface Props {
  lang: Lang;
  onLangChange: (lang: Lang) => void;
  onBack: () => void;
  onSample: (sampleId: string, title: L10n) => void;
}

/** Every Citizen sample, one row per scenario, grouped and filterable (spec 33 step 0.3). */
export function SamplesScreen({ lang, onLangChange, onBack, onSample }: Props) {
  const [samples, setSamples] = useState<Sample[] | null>(null);
  const [offline, setOffline] = useState(false);
  const [filter, setFilter] = useState<SampleGroup | null>(null);
  const heading = useScreenFocus<HTMLHeadingElement>();

  useEffect(() => {
    api
      .samples()
      .then(setSamples)
      .catch(() => setOffline(true));
  }, []);

  const groups = grouped(samples ? scenarios(samples, "citizen") : []);
  const total = groups.reduce((n, g) => n + g.scenarios.length, 0);
  const visible = groups.filter((g) => !filter || g.id === filter);

  return (
    <div className={styles.screen}>
      <header className={styles.samplesHead}>
        <button type="button" className={styles.backBtn} aria-label={T.back[lang]} onClick={onBack}>
          <Icon name="arrowLeft" size={24} strokeWidth={2.25} />
        </button>
        <div className={styles.langToggle} role="group" aria-label={STRINGS.langSwitch[lang]}>
          <button type="button" lang="bn" aria-pressed={lang === "bn"} onClick={() => onLangChange("bn")}>
            বাংলা
          </button>
          <button type="button" lang="en" aria-pressed={lang === "en"} onClick={() => onLangChange("en")}>
            EN
          </button>
        </div>
      </header>

      <div className={styles.samplesBody}>
        <div className={styles.intro}>
          <h1 ref={heading} tabIndex={-1} className={styles.h2}>
            {T.title[lang]}
          </h1>
          <p className={styles.subtle}>{T.lead[lang]}</p>
        </div>

        {offline && (
          <p className={styles.hint} role="status">
            {STRINGS.home.offline[lang]}
          </p>
        )}

        {groups.length > 1 && (
          <div className={styles.chips} role="group" aria-label={T.filter[lang]}>
            <button type="button" className={styles.chip} aria-pressed={filter === null} onClick={() => setFilter(null)}>
              {T.all[lang]} <span className={styles.chipCount}>{formatNumber(total, lang)}</span>
            </button>
            {groups.map((g) => (
              <button key={g.id} type="button" className={styles.chip} data-group={g.id} aria-pressed={filter === g.id} onClick={() => setFilter(g.id)}>
                {g.name[lang]} <span className={styles.chipCount}>{formatNumber(g.scenarios.length, lang)}</span>
              </button>
            ))}
          </div>
        )}

        {visible.map((g) => (
          <section key={g.id} className={styles.gCard} aria-labelledby={`group-${g.id}`}>
            <h2 id={`group-${g.id}`} className={styles.gHead}>
              <Icon name={g.icon} size={20} strokeWidth={2} />
              {g.name[lang]}
            </h2>
            <ul className={styles.gList}>
              {g.scenarios.map((sc) => (
                <li key={sc.id}>
                  <Row scenario={sc} lang={lang} onSample={onSample} />
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

function Row({ scenario, lang, onSample }: { scenario: Scenario; lang: Lang; onSample: Props["onSample"] }) {
  const { primary, entries } = scenario;
  const head = (
    <button type="button" className={styles.gRowBtn} data-sample={primary.id} onClick={() => onSample(primary.id, primary.title)}>
      <span className={styles.gRowText}>
        <span className={styles.sampleName}>
          <span className={styles.sampleNameText}>{primary.title[lang]}</span>
          {primary.new && <span className={styles.newBadge}>{T.new[lang]}</span>}
        </span>
        <span className={styles.sampleSub}>{primary.shows[lang]}</span>
      </span>
      <Icon name="chevronRight" size={20} strokeWidth={2.25} />
    </button>
  );
  if (entries.length < 2) return head;
  // the variants run the same scenario another way: a photo or typed text, or with the company's own policy
  return (
    <div role="group" aria-label={primary.title[lang]}>
      {head}
      <div className={styles.gVariants} role="group" aria-label={T.variants[lang]}>
        {entries.map((e) => (
          <button key={e.id} type="button" className={styles.gPill} data-sample={e.id} onClick={() => onSample(e.id, e.title)}>
            {e.variant?.[lang]}
          </button>
        ))}
      </div>
    </div>
  );
}
