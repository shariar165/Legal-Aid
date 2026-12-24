"use client";

import { textAsOf } from "@/lib/lawAlerts";
import { useLawChanges } from "@/lib/useLawChanges";
import Link from "next/link";
import { Fragment, useState, type ReactNode } from "react";
import type { AnalysisResult, CardKind, CitizenCard } from "@/lib/api";
import { bannerTitle, countryCheckLine, formatNumber, SPEECH_LANG, STRINGS, type Lang } from "@/lib/citizen/i18n";
import type { useSpeech } from "@/lib/citizen/useSpeech";
import { copyText } from "@/lib/copyText";
import { Icon } from "@/components/shared/Icons";
import { HeroChip, MoneyHero } from "@/components/shared/MoneyHero";
import { PromiseStep } from "./PromiseStep";
import { useScreenFocus } from "./useScreenFocus";
import { VoiceNote } from "./VoiceNote";
import styles from "./citizen.module.css";

const T = STRINGS.result;
const LETTER_ID = "letter";

/** Optional override: one number the help button dials directly, e.g. "+8801XXXXXXXXX". */
const HELPDESK_PHONE = process.env.NEXT_PUBLIC_HELPDESK_PHONE;
/* Without the override, the button opens the Probash Bandhu call centre (Wage Earners' Welfare Board, Ministry of
   Expatriates' Welfare): 16135 toll-free from inside Bangladesh, +8809610102030 from abroad, 24 hours.
   Source: Dhaka Tribune, "Control room to remain open during Eid holidays" (March 2026); checked 2026-11-26. */
const PROBASH_BANDHU = [
  { tel: "16135", shown: "16135", where: "helpInBd" },
  { tel: "+8809610102030", shown: "+880 9610 102030", where: "helpAbroad" },
] as const;

interface Props {
  lang: Lang;
  result: AnalysisResult;
  speech: ReturnType<typeof useSpeech>;
  onBack: () => void;
  /** refetch the result after the worker adds what the agent said */
  reload: () => Promise<void>;
}

export function ResultScreen({ lang, result, speech, onBack, reload }: Props) {
  const [open, setOpen] = useState<Partial<Record<CardKind, boolean>>>({});
  const [helpOpen, setHelpOpen] = useState(false);
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);
  const heading = useScreenFocus<HTMLHeadingElement>();
  const { citizen, destination } = result;
  const letter = citizen.letter[lang];
  const letterPlaying = speech.playingId === LETTER_ID;
  const unfinished = result.unfinished ?? [];
  const saidGaps = (result.four_ledgers?.rows ?? []).filter((r) => r.mismatches.some((m) => m.type === "said_vs_paper")).length;
  // spec 32: a law this result cites changed since the check. Citizens get a pointer to the helpdesk, no re-check:
  // a re-check would not rewrite this summary.
  const lawChanged = useLawChanges(result.job_id).changes.length > 0;
  const eosLines = (result.four_ledgers?.claim_projection.lines ?? []).filter(
    (l) => result.risks.find((r) => r.id === l.risk_id)?.rule_id === "PB-END-OF-SERVICE",
  );
  const sectionOf = (id: string) => result.ledger.find((v) => v.claim.citation_id === id && v.section)?.section ?? null;
  const askHelp = () => {
    setHelpOpen(true);
    requestAnimationFrame(() => document.getElementById("help-sheet")?.scrollIntoView({ behavior: "smooth", block: "end" }));
  };

  const helpContent = (
    <>
      <span className={styles.helpMain}>{T.help[lang]}</span>
      <span className={styles.helpSub} lang={lang === "bn" ? "en" : "bn"}>
        {T.helpSub[lang]}
      </span>
    </>
  );

  const [showAll, setShowAll] = useState<Partial<Record<CardKind, boolean>>>({});
  const payCard = citizen.cards.find((c) => c.kind === "pay");
  // a contract with no danger has nothing to do now: no heading over an empty list (spec 36)
  const todoCard = citizen.cards.find((c) => c.kind === "todo" && c.lines.length > 0);
  // the pay card folds into the hero, and what to do moves to the top (spec 29 step 6.1)
  const rest = citizen.cards.filter((c) => c.kind !== "todo" && (c.kind !== "pay" || !result.wage));
  const jump = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  const nav = [
    { id: "sec-danger", label: T.navDanger[lang] },
    ...(saidGaps > 0 || result.four_ledgers ? [{ id: "sec-mismatch", label: T.navMismatch[lang] }] : []),
    ...(todoCard ? [{ id: "sec-todo", label: T.navTodo[lang] }] : []),
    ...(citizen.dangerCount > 0 ? [{ id: "sec-letter", label: T.navLetter[lang] }] : []),
  ];

  /** one card; `max` shows that many lines and opens the rest with a button (spec 29 step 6.1) */
  const renderCard = (card: CitizenCard, opts: { title?: string; max?: number; extra?: ReactNode } = {}) => {
    const all = card.lines;
    // paper shows every line; the screen folds the ones past `max`
    const folded = (i: number) => opts.max !== undefined && !showAll[card.kind] && i >= opts.max;
    const title = opts.title ?? card.title[lang];
    const extra = (
      <>
        {opts.max !== undefined && all.length > opts.max && (
          <button type="button" className={styles.moreLines} aria-expanded={!!showAll[card.kind]} onClick={() => setShowAll((p) => ({ ...p, [card.kind]: !p[card.kind] }))}>
            {showAll[card.kind] ? T.fewerDangers[lang] : T.moreDangers[lang].replace("{n}", formatNumber(all.length - opts.max, lang))}
          </button>
        )}
        {opts.extra}
      </>
    );
    const playing = speech.playingId === card.kind;
    const isOpen = !!open[card.kind];
    const detailsId = `cits-${card.kind}`;
    const spoken = [card.title[lang], card.big?.[lang], ...card.lines.map((l) => l[lang])]
      .filter(Boolean)
      .join("। ");
    return (
      <section id={`sec-${card.kind}`} className={styles.card} data-kind={card.kind} aria-labelledby={`title-${card.kind}`}>
        <div className={styles.cardHead}>
          <h2 id={`title-${card.kind}`} className={styles.cardTitle}>
            {title}
          </h2>
          <button
            type="button"
            className={styles.playBtn}
            aria-label={`${playing ? T.stop[lang] : T.listen[lang]}: ${card.title[lang]}`}
            aria-pressed={playing}
            onClick={() => speech.toggle(card.kind, spoken, SPEECH_LANG[lang])}
          >
            <Icon name={playing ? "pause" : "play"} size={18} strokeWidth={2.5} /> {playing ? T.stop[lang] : T.listen[lang]}
          </button>
        </div>
        {playing && (
          <div className={styles.playTrack}>
            <div className={styles.playFill} style={{ width: `${speech.pct}%` }} />
          </div>
        )}
        {speech.noVoice === card.kind && (
          <VoiceNote lang={lang} />
        )}

        <div className={styles.cardBody}>
          {card.big && <span className={styles.big}>{card.big[lang]}</span>}
          <ul className={styles.lines}>
            {all.map((line, i) => (
              <li key={i} className={styles.line} data-folded={folded(i) || undefined}>
                <span className={styles.lineMark} aria-hidden="true">
                  {all.length > 1 ? `${formatNumber(i + 1, lang)}.` : <span className={styles.lineDot} />}
                </span>
                <span>{line[lang]}</span>
              </li>
            ))}
          </ul>
          {extra}
        </div>

        {card.citations.length > 0 && (
          <>
            <button
              type="button"
              className={styles.detailsBtn}
              aria-expanded={isOpen}
              aria-controls={detailsId}
              onClick={() => setOpen((p) => ({ ...p, [card.kind]: !p[card.kind] }))}
            >
              {T.details[lang]} <Icon name={isOpen ? "chevronDown" : "chevronRight"} size={18} strokeWidth={2.25} />
            </button>
            {isOpen && (
              <div id={detailsId} className={styles.cits}>
                <p className={styles.citsLabel}>{T.basis[lang]}</p>
                <ul className={styles.citList}>
                  {card.citations.map((cit) => (
                    <li key={cit.citation_id} className={styles.cit} data-status={cit.status}>
                      <span className={styles.citSym} aria-hidden="true">
                        <Icon name={cit.status === "verified" ? "check" : "alert"} size={15} strokeWidth={2.5} />
                      </span>
                      <a className={styles.citName} href={cit.url || undefined} target="_blank" rel="noreferrer" title={cit.url ? T.openSource[lang] : undefined}>
                        {cit.name[lang]}
                      </a>
                      <span className={styles.citStatus}>{cit.status === "verified" ? T.verified[lang] : T.partial[lang]}</span>
                      {textAsOf(sectionOf(cit.citation_id), lang) && <span className={styles.citAsOf}>{textAsOf(sectionOf(cit.citation_id), lang)}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </section>
    );
  };

  const copyLetter = async () => {
    const ok = await copyText(letter);
    setCopied(ok ? "yes" : "no");
    if (ok) setTimeout(() => setCopied(null), 2500);
  };

  const shareLetter = async () => {
    if (navigator.share) {
      try {
        await navigator.share({ text: letter });
      } catch {
        /* user cancelled */
      }
    } else {
      void copyLetter();
    }
  };

  return (
    <div className={styles.screen}>
      <header className={styles.resultHead}>
        <button type="button" className={styles.backBtn} aria-label={T.back[lang]} onClick={onBack}>
          <Icon name="arrowLeft" size={24} strokeWidth={2.25} />
        </button>
        <h1 ref={heading} tabIndex={-1} className={styles.resultTitle}>
          {T.title[lang]}
        </h1>
      </header>

      <div className={styles.resultScroll}>
        {/* the money first; with no wage on the paper the danger count is the headline */}
        <div className={styles.heroWrap}>
          <MoneyHero
            result={result}
            lang={lang}
            layout="phone"
            voice="worker"
            level={2}
            headingId="money-title"
            fallback={bannerTitle(citizen.dangerCount, lang, unfinished.length === 0)}
            chips={
              <>
                {result.wage && (citizen.dangerCount > 0 || unfinished.length === 0) && <HeroChip n={citizen.dangerCount} label={T.dangers[lang]} lang={lang} tone={citizen.dangerCount > 0 ? "bad" : undefined} />}
                {saidGaps > 0 && <HeroChip n={saidGaps} label={T.mismatches[lang]} lang={lang} />}
              </>
            }
          >
            {unfinished.map((n) => (
              <p key={n.en} className={styles.heroNotice} role="status">
                <Icon name="alert" size={18} strokeWidth={2.25} />
                <span>{n[lang]}</span>
              </p>
            ))}
            {citizen.dangerCount > 0 && <p className={styles.heroNote}>{T.bannerBody[lang]}</p>}
            {result.stats.claims > 0 && (
              <Link href={`/counsel/${result.job_id}#checks`} className={styles.trustLine}>
                <Icon name="shieldCheck" size={18} strokeWidth={2.25} />
                {T.trust[lang].replace("{n}", formatNumber(result.stats.claims, lang)).replace("{d}", formatNumber(result.stats.dropped, lang))}
              </Link>
            )}
            {lawChanged && (
              <p className={styles.heroNotice} role="status">
                <Icon name="bell" size={18} strokeWidth={2.25} />
                <span>
                  {T.lawChanged[lang]}{" "}
                  {HELPDESK_PHONE ? (
                    <a href={`tel:${HELPDESK_PHONE}`}>{T.lawChangedHelp[lang]}</a>
                  ) : (
                    <button type="button" className={styles.linkBtn} onClick={askHelp}>
                      {T.lawChangedHelp[lang]}
                    </button>
                  )}
                </span>
              </p>
            )}
            {payCard && result.wage && (
              <details className={styles.payWorkings}>
                <summary>
                  {T.payWorkings[lang]}
                  <Icon name="chevronDown" size={18} strokeWidth={2.25} />
                </summary>
                <ul>
                  {payCard.lines.map((l, i) => (
                    <li key={i}>{l[lang]}</li>
                  ))}
                  {/* spec 33 step 3.3: the end-of-service award the contract takes away, with its arithmetic */}
                  {eosLines.map((l) => (
                    <li key={`eos-${l.risk_id}`}>
                      {l.label[lang]} = {l.currency} {l.amount.toLocaleString("en-US")}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </MoneyHero>
        </div>

        {/* first screen (spec 29 step 6.1): the hero, then the actions (four at most, from the backend) and the letter button */}
        {todoCard && (
          <section id="sec-todo" className={styles.nowBlock} aria-labelledby="now-title">
            <h2 id="now-title" className={styles.nowTitle}>
              {T.nowTitle[lang]}
            </h2>
            <ol className={styles.nowList}>
              {todoCard.lines.map((l, i) => (
                <li key={i}>{l[lang]}</li>
              ))}
            </ol>
            {citizen.dangerCount > 0 && (
              <button type="button" className={styles.btnMain} onClick={() => jump("sec-letter")}>
                <span className={styles.withIcon}>
                  <Icon name="send" size={20} strokeWidth={2.25} />
                  {T.sendLetter[lang]}
                </span>
              </button>
            )}
          </section>
        )}

        <nav className={styles.sectionBar} aria-label={T.sectionsNav[lang]}>
          {nav.map((n) => (
            <button key={n.id} type="button" onClick={() => jump(n.id)}>
              {n.label}
            </button>
          ))}
        </nav>

        {destination && (
          <section className={styles.countryCard} data-supported={destination.supported} aria-label={T.workIn[lang]}>
            <p className={styles.countryName}>
              <Icon name="pin" size={20} strokeWidth={2} /> {destination.name[lang]}
            </p>
            <p className={styles.countryLine}>{countryCheckLine(destination, lang)}</p>
            {destination.help && (
              <p className={styles.countryLine}>
                {T.helpThere[lang]} <strong>{destination.help[lang]}</strong>
              </p>
            )}
          </section>
        )}

        {result.route.scope_note && (
          <section className={styles.countryCard} data-supported={false}>
            <p className={styles.countryLine}>{result.route.scope_note[lang]}</p>
          </section>
        )}

        {result.route.regime_note && (
          /* a domestic-work contract: the law that governs it instead of the general labour law (spec 33 step 1.2) */
          <section className={styles.countryCard} data-supported={result.route.excluded.length > 0}>
            <p className={styles.countryLine}>{result.route.regime_note[lang]}</p>
            {result.route.regime_link && (
              <p className={styles.countryLine}>
                <a className={styles.countryLink} href={result.route.regime_link} target="_blank" rel="noreferrer">
                  {T.regimeExplainer[lang]}
                </a>
              </p>
            )}
          </section>
        )}

        {rest.map((card) => {
          // the step comes right after the dangers (and the employer-policy card), before deadlines
          const stepHere = card === rest.findLast((c) => c.kind === "danger" || c.kind === "policy");
          return (
            <Fragment key={card.kind}>
              {renderCard(card, card.kind === "danger" ? { max: 4 } : {})}
              {stepHere && (
                <div id="sec-mismatch">
                  <PromiseStep lang={lang} result={result} reload={reload} />
                </div>
              )}
            </Fragment>
          );
        })}
        {citizen.dangerCount > 0 && (
          <section id="sec-letter" className={styles.card} data-kind="letter" aria-labelledby="title-letter">
            <div className={styles.cardHead}>
              <h2 id="title-letter" className={styles.cardTitle}>
                {T.letterTitle[lang]}
              </h2>
              <button
                type="button"
                className={styles.playBtn}
                aria-label={`${letterPlaying ? T.stop[lang] : T.listen[lang]}: ${T.letterTitle[lang]}`}
                aria-pressed={letterPlaying}
                onClick={() => speech.toggle(LETTER_ID, letter, SPEECH_LANG[lang])}
              >
                <Icon name={letterPlaying ? "pause" : "play"} size={18} strokeWidth={2.5} /> {letterPlaying ? T.stop[lang] : T.listen[lang]}
              </button>
            </div>
            {speech.noVoice === LETTER_ID && (
              <VoiceNote lang={lang} />
            )}
            <div className={styles.cardBody}>
              <p className={styles.letterSub}>{T.letterSub[lang]}</p>
              {/* it scrolls on a small screen, so a keyboard must be able to reach it */}
              <pre className={styles.letterText} tabIndex={0} aria-label={T.letterTitle[lang]}>
                {letter}
              </pre>
              <div className={styles.twoUp}>
                <button type="button" className={styles.btnSolid} onClick={copyLetter}>
                  {copied === "yes" ? (
                    <span className={styles.withIcon}>
                      <Icon name="check" size={18} strokeWidth={2.5} />
                      {T.copied[lang]}
                    </span>
                  ) : (
                    T.copy[lang]
                  )}
                </button>
                <button type="button" className={styles.btnOutline} onClick={shareLetter}>
                  {T.share[lang]}
                </button>
              </div>
              {copied === "no" && (
                <p className={styles.formError} role="alert">
                  <Icon name="alert" size={18} strokeWidth={2.25} />
                  {T.copyFailed[lang]}
                </p>
              )}
            </div>
          </section>
        )}

        <Link href={`/counsel/${result.job_id}`} className={styles.memoLink}>
          <span className={styles.memoMain}>
            {T.memoLink[lang]}
            <Icon name="arrowRight" size={18} strokeWidth={2.25} />
          </span>
          <span className={styles.memoSub}>{T.memoSub[lang]}</span>
        </Link>

        <p className={styles.resultFoot}>
          {T.disclaimer[lang]}
          {result.llm_mode === "fake" && (
            <>
              <br />
              {T.offlineMode[lang]}
            </>
          )}
        </p>
      </div>

      <div className={styles.helpBar}>
        {HELPDESK_PHONE ? (
          <a className={styles.helpBtn} href={`tel:${HELPDESK_PHONE}`}>
            {helpContent}
          </a>
        ) : (
          <>
            {/* a call needs a tel: link: the sheet offers the two numbers, shown as text so a computer shows them too */}
            {helpOpen && (
              <div id="help-sheet" className={styles.helpSheet} role="group" aria-labelledby="help-sheet-title">
                <p id="help-sheet-title" className={styles.helpSheetTitle}>
                  {T.helpSheetTitle[lang]}
                </p>
                {PROBASH_BANDHU.map((n) => (
                  <a key={n.tel} className={styles.helpNumber} href={`tel:${n.tel}`}>
                    <span className={styles.helpNumberMain} lang="en">
                      {n.shown}
                    </span>
                    <span className={styles.helpNumberSub}>{T[n.where][lang]}</span>
                  </a>
                ))}
              </div>
            )}
            <button type="button" className={styles.helpBtn} aria-expanded={helpOpen} aria-controls="help-sheet" onClick={() => setHelpOpen((o) => !o)}>
              {helpContent}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
