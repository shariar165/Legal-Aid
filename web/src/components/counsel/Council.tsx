"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import {
  api,
  serverAway,
  type AnalysisResult,
  type BenchOpinion,
  type BenchResult,
  type ChangedBecause,
  type ChatTurn,
  type CouncilLanguage,
  type CouncilMember,
  type CouncilReply,
  type CouncilRuling,
  type CouncilVote,
  type PersonaId,
  type Risk,
  type Section,
  type Severity,
} from "@/lib/api";
import type { Lang } from "@/lib/citizen/i18n";
import { copyText } from "@/lib/copyText";
import { readChat, saveChat } from "@/lib/councilChats";
import { ERRORS } from "@/lib/errors";
import { benchAgrees, benchWords, clauseRefs, disputes, withClauseNumbers, type ClauseRef } from "@/lib/labels";
import { citeLabel, SEVERITY_LABEL } from "./format";
import { Icon } from "@/components/shared/Icons";
import { PixelSticker } from "./PixelSticker";
import styles from "./counsel.module.css";

/* the deliberation's pixel brawl: client-only and split out, so its sprites load only when a deliberation starts */
const CouncilFight = dynamic(() => import("./CouncilFight"), { ssr: false, loading: () => <div className={styles.fight} /> });

/* The three council members. Lenses, names and titles mirror backend/ain/agents/bench.py PERSONAS;
   the API adds each member's live model. The lens is the label; the name is flavour. */
export const PERSONA_IDS: PersonaId[] = ["happy", "proud", "gloomy"];

const FALLBACK: Record<PersonaId, CouncilMember> = {
  happy: { id: "happy", name: "Sunny", title: "the Constructive AI", tagline: "Every bad clause has a fix. Let's find it.", seat: "Justice A", model: "", lens: "Remedies" },
  proud: { id: "proud", name: "Regal", title: "the Proud AI", tagline: "The words decide, so I read them closely.", seat: "Justice B", model: "", lens: "Text" },
  gloomy: { id: "gloomy", name: "Grey", title: "the Gloomy AI", tagline: "Assume it will go wrong. It usually does.", seat: "Justice C", model: "", lens: "Enforcement" },
};

/* the reasoning lens, shown first; the persona name follows as flavour */
const LENS: Record<PersonaId, string> = { happy: "Remedies", proud: "Text", gloomy: "Enforcement" };
const ROLE_LINE: Record<PersonaId, string> = {
  happy: "Looks for the fix",
  proud: "Reads the statute strictly",
  gloomy: "Asks what can go wrong",
};
/* the stickers' tilt in the empty-chat hero, as in the design */
const TILT: Record<PersonaId, number> = { happy: -5, proud: 3, gloomy: -2 };

export type CouncilTarget = PersonaId | "all";

export interface CouncilNav {
  target: CouncilTarget;
  riskId: string | null;
  setTarget: (t: CouncilTarget) => void;
  setRiskId: (id: string | null) => void;
  /* switch to the Council tab, pick who answers and what about, and scroll to the chat */
  open: (target: CouncilTarget, riskId?: string | null) => void;
}

export function memberName(id: PersonaId) {
  return FALLBACK[id].name;
}

/* "Remedies · Sunny" */
export function memberLabel(id: PersonaId) {
  return `${LENS[id]} · ${FALLBACK[id].name}`;
}

/* ------------------------------------------------------------------ Avatar */

/* The member's pixel mood sticker; animated only where it is the focus (empty chat, thinking). */
export function CouncilAvatar({ persona, size = 36, animate = false }: { persona: PersonaId; size?: number; animate?: boolean }) {
  const m = FALLBACK[persona];
  return (
    <span className={styles.sticker} data-persona={persona} style={{ width: size, height: size }} role="img" aria-label={`${LENS[persona]}: ${m.name}, ${m.title}`}>
      <PixelSticker persona={persona} size={size} animate={animate} />
    </span>
  );
}

/* The empty-chat hero: the three stickers, large, animated and captioned with their lens. */
function CouncilStickers({ size }: { size: number }) {
  return (
    <div className={styles.stickerRow}>
      {PERSONA_IDS.map((p) => (
        <figure key={p} className={styles.stickerFig} data-persona={p}>
          <span style={{ transform: `rotate(${TILT[p]}deg)` }}>
            <CouncilAvatar persona={p} size={size} animate />
          </span>
          <figcaption>{LENS[p]}</figcaption>
        </figure>
      ))}
    </div>
  );
}

/* Three overlapping badges, used in the toolbar and on risk cards. */
export function CouncilFaces({ size = 22 }: { size?: number }) {
  return (
    <span className={styles.faces}>
      {PERSONA_IDS.map((p) => (
        <CouncilAvatar key={p} persona={p} size={size} />
      ))}
    </span>
  );
}

function dissents(o: BenchOpinion, b: BenchResult) {
  return o.verdict !== b.majority_verdict || o.severity !== b.majority_severity;
}

/* The ruling as plain text (vote table, risk card, evidence file): the verdict and severity, then the severity votes,
   muted, when they differ (`votes={false}`: the caller already draws them). */
export function BenchVerdict({ bench, lang = "en", votes = true }: { bench: BenchResult; lang?: Lang; votes?: boolean }) {
  const w = benchWords(bench, lang);
  return (
    <span className={styles.benchWords}>
      <b>{w.verdict}</b>
      {w.severity && <> · {w.severity}</>}
      {votes && w.votes && <span className={styles.benchVotes}> (votes: {w.votes})</span>}
    </span>
  );
}

/* Each member's severity vote on one benched risk (risk card). */
export function MemberVotes({ bench }: { bench: BenchResult }) {
  return (
    <span className={styles.memberVotes}>
      {bench.opinions
        .filter((o) => o.persona)
        .map((o) => (
          <span key={o.seat} className={styles.memberVote} data-dissent={dissents(o, bench)} title={`${memberLabel(o.persona as PersonaId)}: ${o.verdict}, ${o.severity}`}>
            <CouncilAvatar persona={o.persona as PersonaId} size={20} />
            {SEVERITY_LABEL[o.severity]}
          </span>
        ))}
    </span>
  );
}

/* ------------------------------------------------------------------ copy */

const COPY = {
  en: {
    whole: ["Should I sign this contract as it stands?", "What should I negotiate first?", "Where do you disagree with each other, and why?"],
    risk: ["How do I fix this clause?", "What happens if I sign it anyway?", "How serious is this, really?"],
    placeholder: (who: string, phone: boolean) => (phone ? `Ask ${who}…` : `Ask ${who} a question…`),
  },
  bn: {
    whole: ["এই চুক্তিতে কি এখনই সই করা উচিত?", "আগে কোন শর্ত নিয়ে দর-কষাকষি করব?", "আপনারা কোথায় একমত নন, আর কেন?"],
    risk: ["এই শর্তটি কীভাবে ঠিক করব?", "তবুও সই করলে কী হতে পারে?", "এটা আসলে কতটা গুরুতর?"],
    placeholder: (_who: string, phone: boolean) => (phone ? "বাংলায় প্রশ্ন করুন…" : "কাউন্সিলকে বাংলায় প্রশ্ন করুন…"),
  },
} as const;

/* the phone breakpoint from counsel.module.css: the composer is one short line there, so its placeholder must be too */
const PHONE = "(max-width: 640px)";

function useIsPhone() {
  return useSyncExternalStore(
    (onChange) => {
      const mq = window.matchMedia(PHONE);
      mq.addEventListener("change", onChange);
      return () => mq.removeEventListener("change", onChange);
    },
    () => window.matchMedia(PHONE).matches,
    () => false,
  );
}

const AGREEMENT: Record<CouncilRuling["agreement"], { label: string; detail: string; votes: number }> = {
  unanimous: { label: "Unanimous", detail: "All three members agree", votes: 3 },
  majority: { label: "Majority", detail: "Two of three members agree", votes: 2 },
  split: { label: "Split", detail: "The members did not agree", votes: 1 },
};

const CONFIDENCE_LABEL = { high: "High confidence", medium: "Medium confidence", low: "Low confidence" } as const;

/* ------------------------------------------------------------------ state */

interface Exchange {
  id: number;
  question: string;
  members: PersonaId[];
  riskId: string | null;
  topic: string;
  language: CouncilLanguage;
  round1: CouncilReply[];
  round2: CouncilReply[];
  ruling: CouncilRuling | null;
  status: "asking" | "answered" | "deliberating" | "ruled";
}

function historyOf(exchanges: Exchange[]): ChatTurn[] {
  const turns: ChatTurn[] = [];
  for (const x of exchanges) {
    if (x.status === "asking") continue;
    turns.push({ speaker: "user", text: x.question });
    for (const r of [...x.round1, ...x.round2]) {
      // a revision that did not count must not become the member's position in the next question's history
      const position = r.flip_basis === "pressure" ? x.round1.find((f) => f.member === r.member)?.position : r.position;
      turns.push({ speaker: r.member, text: (position ? `${position}. ` : "") + r.text });
    }
  }
  return turns.slice(-8);
}

function errorText(e: unknown) {
  return serverAway(e) ? `${ERRORS.offline.title.en}. ${ERRORS.offline.body.en}` : (e as Error).message.replace(/^\d+: /, "");
}

/** The chat this tab already had about this analysis (spec 36): a refresh keeps it. A question that was still waiting
 *  for its answer is gone, and a deliberation that was cut short can be asked for again. */
const savedChat = (jobId: string): Exchange[] =>
  readChat<Exchange>(jobId)
    .filter((x) => x.status !== "asking")
    .map((x) => (x.status === "deliberating" ? { ...x, status: "answered" } : x));

/** how many disputes show before "Show all" */
const DISPUTES_SHOWN = 3;

/* ------------------------------------------------------------------ Panel */

export function CouncilPanel({ result, nav }: { result: AnalysisResult; nav: CouncilNav }) {
  const [members, setMembers] = useState<CouncilMember[]>(PERSONA_IDS.map((p) => FALLBACK[p]));
  const [exchanges, setExchanges] = useState<Exchange[]>(() => savedChat(result.job_id));
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [language, setLanguage] = useState<CouncilLanguage>(() => exchanges.at(-1)?.language ?? "en");
  const [allDisputes, setAllDisputes] = useState(false);
  const phone = useIsPhone();
  const logRef = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const nextId = useRef(exchanges.reduce((n, x) => Math.max(n, x.id + 1), 0));

  useEffect(() => saveChat(result.job_id, exchanges), [result.job_id, exchanges]);

  useEffect(() => {
    let alive = true;
    api
      .council()
      .then((m) => alive && setMembers(m))
      .catch(() => {
        /* keep the built-in names; models stay blank */
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    const log = logRef.current;
    if (!log || log.offsetParent === null) return; // the panel stays mounted (hidden) while other views show
    if (log.scrollHeight > log.clientHeight + 4) {
      // desktop: the log is its own scroll box; scroll it, never the page
      log.scrollTo({ top: log.scrollHeight, behavior: "smooth" });
    } else if (exchanges.length) {
      // phone: the conversation flows with the page; bring the newest part into view above the composer
      const last = log.lastElementChild?.lastElementChild;
      last?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [exchanges, error]);

  useEffect(() => {
    // grow the composer with its content, up to the CSS max-height
    const box = boxRef.current;
    if (!box) return;
    box.style.height = "auto";
    // measuring while the panel is hidden gives 0, so an empty box keeps its natural one-row height
    if (draft && box.scrollHeight) box.style.height = `${box.scrollHeight}px`;
  }, [draft]);

  // spec 29 step 5.3: disagreement first. Only risks that are still in the memo: the others can't be asked about.
  const disputed = disputes(result.risks);
  const onlySeverity = disputed.every((d) => d.about === "severity");
  const contested = (r: Risk) => disputed.some((d) => d.risk.id === r.id);
  const benched = result.risks.filter((r) => r.bench).sort((a, b) => Number(contested(b)) - Number(contested(a)));
  const live = result.risks.filter((r) => r.status !== "dropped");
  const sections = useMemo(() => {
    const m = new Map<string, Section>();
    for (const v of result.ledger) if (v.section) m.set(v.section.citation_id, v.section);
    return m;
  }, [result.ledger]);
  const refs = useMemo(() => clauseRefs(result.document.clauses), [result.document.clauses]);

  const busy = exchanges.some((x) => x.status === "asking" || x.status === "deliberating");
  const who = nav.target === "all" ? "the entire council" : memberLabel(nav.target);
  const topic = nav.riskId ? (live.find((r) => r.id === nav.riskId)?.title.en ?? "this risk") : "the whole contract";
  const model = (id: PersonaId) => members.find((m) => m.id === id)?.model;
  const prompts = nav.riskId ? COPY[language].risk : COPY[language].whole;

  const patch = (id: number, p: Partial<Exchange>) => setExchanges((cur) => cur.map((x) => (x.id === id ? { ...x, ...p } : x)));

  const send = async (text: string) => {
    const message = text.trim();
    if (!message || busy) return;
    const targets = nav.target === "all" ? PERSONA_IDS : [nav.target];
    const id = nextId.current++;
    const history = historyOf(exchanges);
    setError(null);
    setExchanges((cur) => [
      ...cur,
      { id, question: message, members: targets, riskId: nav.riskId, topic, language, round1: [], round2: [], ruling: null, status: "asking" },
    ]);
    setDraft("");
    try {
      const { replies } = await api.councilChat(result.job_id, { message, members: targets, risk_id: nav.riskId, history, language });
      patch(id, { round1: replies, status: "answered" });
    } catch (e) {
      // a rejected question (e.g. it contained an identifier) must not stay in the history sent with the next one
      setExchanges((cur) => cur.filter((x) => x.id !== id));
      setError(errorText(e));
      setDraft(message);
    }
  };

  const deliberate = async (x: Exchange) => {
    if (busy) return;
    setError(null);
    patch(x.id, { status: "deliberating" });
    try {
      const history = historyOf(exchanges.filter((e) => e.id < x.id));
      const { rebuttals, ruling } = await api.councilDeliberate(result.job_id, {
        message: x.question,
        replies: x.round1,
        risk_id: x.riskId,
        history,
        language: x.language,
      });
      patch(x.id, { round2: rebuttals, ruling, status: "ruled" });
    } catch (e) {
      patch(x.id, { status: "answered" });
      setError(errorText(e));
    }
  };

  const reviewed = benched.length;
  const agreed = benched.filter((r) => benchAgrees(r.bench!).law).length;
  const agreedFully = benched.filter((r) => benchAgrees(r.bench!).law && benchAgrees(r.bench!).severity).length;
  const flagged = benched.filter((r) => r.bench!.human_review).length;

  return (
    <div className={styles.council}>
      <header className={styles.viewHead}>
        <h1 className={styles.viewTitle}>Ask the council</h1>
        <p className={`${styles.viewLead} ${styles.longOnly}`}>
          Three AI reviewers from different model families, each with a different temperament. Ask a question, then let them deliberate: they answer
          each other and the Chief Justice writes a ruling. They may only cite law that passed verification.
        </p>
        <p className={`${styles.viewLead} ${styles.shortOnly}`}>Ask a question, then let the three members deliberate. They cite only verified law.</p>
      </header>

      {disputed.length > 0 && (
        <section className={styles.disputeStrip} aria-labelledby="dispute-title">
          <h2 id="dispute-title" className={styles.disputeTitle}>
            <Icon name="alert" size={16} />
            {onlySeverity ? "Where they rate it differently" : "Where they disagree"} <span className={styles.count}>{disputed.length}</span>
          </h2>
          {onlySeverity && <p className={styles.disputeLead}>All of them agree on what the law says; they differ on how serious it is. Each is flagged for a lawyer.</p>}
          <ul>
            {disputed.slice(0, allDisputes ? undefined : DISPUTES_SHOWN).map(({ risk: r, how }) => (
              <li key={r.id}>
                <button type="button" aria-pressed={nav.riskId === r.id} onClick={() => nav.setRiskId(r.id)}>
                  <span className={styles.sevDot} data-sev={r.severity} />
                  {r.title.en}
                  <span className={styles.disputeWhy}>{how}</span>
                </button>
              </li>
            ))}
          </ul>
          {disputed.length > DISPUTES_SHOWN && (
            <button type="button" className={styles.disputeMore} aria-expanded={allDisputes} onClick={() => setAllDisputes((v) => !v)}>
              {allDisputes ? "Show fewer" : `Show ${disputed.length - DISPUTES_SHOWN} more`}
            </button>
          )}
        </section>
      )}

      <div className={styles.councilGrid}>
        {/* ---------------- who answers and about what */}
        <aside className={styles.rail} aria-label="Council settings">
          <p className={`${styles.railLabel} ${styles.labelSm}`} id="council-who">
            Who answers
          </p>
          <div className={styles.memberList} role="radiogroup" aria-labelledby="council-who">
            <button type="button" role="radio" aria-checked={nav.target === "all"} className={styles.member} onClick={() => nav.setTarget("all")}>
              <span className={styles.memberAll}>
                <Icon name="users" size={18} />
              </span>
              <span className={styles.memberText}>
                <b>
                  <span className={styles.longOnly}>Entire council</span>
                  <span className={styles.shortOnly}>All</span>
                </b>
                <span>All three answer, then they can deliberate</span>
              </span>
            </button>
            {members.map((m) => (
              <button
                key={m.id}
                type="button"
                role="radio"
                aria-checked={nav.target === m.id}
                className={styles.member}
                data-persona={m.id}
                title={m.model ? `${m.name} answers on ${m.model}` : undefined}
                onClick={() => nav.setTarget(m.id)}
              >
                <CouncilAvatar persona={m.id} size={36} />
                <span className={styles.memberText}>
                  <b>
                    {LENS[m.id]} <em>{m.name}</em>
                  </b>
                  <span>{ROLE_LINE[m.id]}</span>
                </span>
              </button>
            ))}
          </div>

          <label className={styles.topic}>
            <span className={`${styles.railLabel} ${styles.labelSm}`}>Topic</span>
            <select value={nav.riskId ?? ""} onChange={(e) => nav.setRiskId(e.target.value || null)}>
              <option value="">The whole contract</option>
              {live.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title.en}
                </option>
              ))}
            </select>
          </label>

          <div className={styles.topic}>
            <span className={`${styles.railLabel} ${styles.labelSm}`} id="council-lang">
              Answer language
            </span>
            <div className={styles.langSwitch} role="radiogroup" aria-labelledby="council-lang">
              <button type="button" role="radio" aria-checked={language === "en"} aria-label="English" onClick={() => setLanguage("en")}>
                <span className={styles.longOnly}>English</span>
                <span className={styles.shortOnly}>EN</span>
              </button>
              <button type="button" role="radio" aria-checked={language === "bn"} lang="bn" aria-label="বাংলা" onClick={() => setLanguage("bn")}>
                বাংলা
              </button>
            </div>
          </div>

          {reviewed > 0 && (
            <div className={styles.railRecord}>
              <span className={styles.railLabel}>Council record</span>
              <dl>
                <div>
                  <dt>Serious risks reviewed</dt>
                  <dd>{reviewed}</dd>
                </div>
                <div>
                  <dt>Agreed on the law</dt>
                  <dd>{agreed}</dd>
                </div>
                <div>
                  <dt>Agreed on the severity too</dt>
                  <dd>{agreedFully}</dd>
                </div>
                <div data-tone={flagged ? "warn" : undefined}>
                  <dt>Flagged for human review</dt>
                  <dd>{flagged}</dd>
                </div>
              </dl>
            </div>
          )}
        </aside>

        {/* ---------------- conversation */}
        <section id="council-chat" className={styles.chat} aria-label="Council conversation">
          <div className={styles.chatHead}>
            <Icon name="message" size={16} />
            <span>
              Asking <b>{who}</b> about <b>{topic}</b>
              {language === "bn" && (
                <span className={styles.chatLang} lang="bn">
                  বাংলায় উত্তর
                </span>
              )}
            </span>
          </div>

          <div ref={logRef} className={styles.chatLog} aria-live="polite">
            {exchanges.length === 0 && (
              <div className={styles.emptyChat}>
                <CouncilStickers size={phone ? 64 : 88} />
                <p className={styles.emptyTitle}>The council is ready</p>
                <p>Pick a starting question, or write your own below. With the entire council, you can then ask them to deliberate.</p>
                <div className={styles.prompts}>
                  {prompts.map((p) => (
                    <button key={p} type="button" className={styles.prompt} lang={language} onClick={() => void send(p)}>
                      <Icon name="sparkle" size={16} />
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {exchanges.map((x) => (
              <ExchangeView key={x.id} x={x} sections={sections} refs={refs} busy={busy} onDeliberate={() => void deliberate(x)} />
            ))}

            {error && (
              <p className={styles.errorBox} role="alert">
                <Icon name="alert" size={16} />
                {error}
              </p>
            )}
          </div>

          <form
            className={styles.composer}
            onSubmit={(e) => {
              e.preventDefault();
              void send(draft);
            }}
          >
            {exchanges.length > 0 && (
              <div className={styles.quickRow} aria-label="Suggested questions">
                {prompts.map((p) => (
                  <button key={p} type="button" className={styles.quick} lang={language} disabled={busy} onClick={() => void send(p)}>
                    {p}
                  </button>
                ))}
              </div>
            )}
            <div className={styles.composerBox}>
              <textarea
                ref={boxRef}
                value={draft}
                rows={1}
                maxLength={1000}
                lang={language}
                placeholder={COPY[language].placeholder(who, phone)}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void send(draft);
                  }
                }}
                aria-label="Your question to the council"
              />
              <button type="submit" className={styles.sendBtn} disabled={!draft.trim() || busy} aria-label="Send question">
                <Icon name="send" size={18} />
              </button>
            </div>
            <p className={styles.composerNote}>
              <Icon name="lock" size={13} />
              <span>
                Don&apos;t type names, phone numbers or ID numbers.<span className={styles.longOnly}> Enter to send, Shift+Enter for a new line.</span>{" "}
                Information only, not formal legal advice.
              </span>
            </p>
          </form>
        </section>
      </div>

      {/* ---------------- past votes */}
      {benched.length > 0 && (
        <section className={styles.votes} aria-labelledby="votes-title">
          <div className={styles.sectionHead}>
            <h2 id="votes-title" className={styles.sectionTitle}>
              How the council voted on each serious risk
            </h2>
            <span className={styles.sectionMeta}>
              {agreed} of {reviewed} agreed on the law{flagged ? ` · ${flagged} flagged for human review` : ""}
            </span>
          </div>
          <div className={styles.voteTable}>
            <div className={styles.voteHeadRow} aria-hidden="true">
              <span>Risk</span>
              {PERSONA_IDS.map((p) => (
                <span key={p} className={styles.voteHeadMember} data-persona={p}>
                  <CouncilAvatar persona={p} size={20} />
                  {LENS[p]}
                </span>
              ))}
              <span>Outcome</span>
            </div>
            {benched.map((r) => {
              const b = r.bench!;
              const settled = !b.human_review;
              const sameFamily = Boolean(b.same_family?.length);
              return (
                <details key={r.id} className={styles.voteCase}>
                  <summary>
                    <span className={styles.voteTitle}>
                      <Icon name="chevronRight" size={16} className={styles.voteChevron} />
                      <span>
                        {r.title.en}
                        {r.status === "dropped" && <span className={styles.voteLeftOut}> · left out of the memo</span>}
                      </span>
                    </span>
                    {PERSONA_IDS.map((p) => {
                      const o = b.opinions.find((x) => x.persona === p);
                      return (
                        <span key={p} className={styles.voteCell} data-dissent={o ? dissents(o, b) : undefined}>
                          {o ? (
                            <span className={styles.sevPill} data-sev={o.severity} title={`${memberLabel(p)}: ${SEVERITY_LABEL[o.severity]}`}>
                              <span className={styles.voteWho}>
                                <CouncilAvatar persona={p} size={18} />
                              </span>
                              {SEVERITY_LABEL[o.severity]}
                            </span>
                          ) : b.no_opinion?.length ? (
                            <span className={styles.voteWho} title={`${memberLabel(p)} gave no opinion: its model could not be reached`}>
                              no opinion
                            </span>
                          ) : (
                            "—"
                          )}
                        </span>
                      );
                    })}
                    <span className={styles.voteOutcome} data-split={!settled}>
                      <Icon name={settled ? "check" : "flag"} size={14} />
                      <span>
                        <BenchVerdict bench={b} />
                        {!settled && <span className={styles.srOnly}> · flagged for human review</span>}
                        {sameFamily && <span className={styles.familyMark}> · same family*</span>}
                      </span>
                    </span>
                  </summary>
                  <div className={styles.voteBody}>
                    <p className={styles.majority}>
                      <b>{b.agreement === "split" ? "Chief Justice's note." : "Majority opinion."}</b> {b.majority_opinion}
                    </p>
                    {sameFamily && (
                      <p className={styles.dissentNote}>
                        <Icon name="info" size={14} />
                        <span>
                          <b>* Same family.</b> After a fallback, {b.same_family!.join(" and ")} answered with models of one family, so
                          their agreement is less independent than three different models&apos; would be.
                        </span>
                      </p>
                    )}
                    {b.dissent && (
                      <p className={styles.dissentNote}>
                        <Icon name="flag" size={14} />
                        <span>
                          <b>Dissent.</b> {b.dissent}
                          {b.human_review && ` This risk is flagged for a human lawyer to review${b.review_reason ? ` (${b.review_reason})` : ""}.`}
                        </span>
                      </p>
                    )}
                    {!b.dissent && b.human_review && (
                      <p className={styles.dissentNote}>
                        <Icon name="flag" size={14} />
                        <span>
                          This risk is flagged for a human lawyer to review{b.review_reason ? ` (${b.review_reason})` : ""}.
                        </span>
                      </p>
                    )}
                    {b.opinions.map((o) => (
                      <div key={o.seat} className={styles.opinion}>
                        {o.persona && <CouncilAvatar persona={o.persona} size={28} />}
                        <div>
                          <p className={styles.opinionHead}>
                            <b>{o.persona ? memberLabel(o.persona) : o.seat}</b> rated it <span className={styles.sevDot} data-sev={o.severity} />
                            {SEVERITY_LABEL[o.severity].toLowerCase()}
                            {o.revised && <span className={styles.revised}>Revised after deliberation</span>}
                          </p>
                          <p>{o.reasoning}</p>
                          <code className={styles.judgeModel}>
                            {o.fallback && o.fallback_reason ? (
                              `${o.fallback_reason}, fell back to ${o.model}`
                            ) : (
                              <>
                                {o.model || (o.persona && model(o.persona))}
                                {o.fallback && " · fallback"}
                                {o.recorded && !o.fallback && " · recorded"}
                              </>
                            )}
                          </code>
                        </div>
                      </div>
                    ))}
                    {r.status !== "dropped" && (
                      <button type="button" className={styles.linkBtn} onClick={() => nav.open("all", r.id)}>
                        Discuss this risk with the council <Icon name="arrowRight" size={14} />
                      </button>
                    )}
                  </div>
                </details>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ one question and its answers */

/* The members answer with the ids their context uses ("C5"); people read the contract's own numbers. Only the drawing
   changes: the stored answers keep the ids, because they go back to the council with the next question. */
const replyToRead = (r: CouncilReply, refs: Map<string, ClauseRef>): CouncilReply => ({
  ...r,
  position: withClauseNumbers(r.position, refs),
  text: withClauseNumbers(r.text, refs),
  changed_because: r.changed_because && { ...r.changed_because, label: withClauseNumbers(r.changed_because.label, refs) },
});
const rulingToRead = (r: CouncilRuling, refs: Map<string, ClauseRef>): CouncilRuling => ({
  ...r,
  consensus: withClauseNumbers(r.consensus, refs),
  next_step: withClauseNumbers(r.next_step, refs),
  disagreements: r.disagreements.map((d) => ({ ...d, point: withClauseNumbers(d.point, refs) })),
});

interface ExchangeViewProps {
  x: Exchange;
  sections: Map<string, Section>;
  refs: Map<string, ClauseRef>;
  busy: boolean;
  onDeliberate: () => void;
}

function ExchangeView({ x, sections, refs, busy, onDeliberate }: ExchangeViewProps) {
  const many = x.members.length > 1;
  return (
    <div className={styles.exchange}>
      <div className={styles.msgUserWrap}>
        <p className={styles.msgUser} lang={x.language}>
          {x.question}
        </p>
        {x.riskId && <span className={styles.msgTopic}>About: {x.topic}</span>}
      </div>

      {many && x.status !== "asking" && <RoundLabel n={1} text="First answers" />}
      {x.status === "asking" ? (
        <Thinking members={x.members} />
      ) : (
        x.round1.map((r) => <ReplyCard key={`1-${r.member}`} r={replyToRead(r, refs)} sections={sections} lang={x.language} />)
      )}

      {many && x.status === "answered" && (
        <div className={styles.deliberateBar}>
          <span>
            <b>Want a single answer?</b> Let the members respond to each other, then the Chief Justice writes the council&apos;s ruling.
          </span>
          <button type="button" className={styles.primaryBtn} disabled={busy} onClick={onDeliberate}>
            <Icon name="gavel" size={16} />
            Hold a deliberation
          </button>
        </div>
      )}

      {(x.status === "deliberating" || x.status === "ruled") && <RoundLabel n={2} text="Deliberation · the members answer each other" />}
      {x.status === "deliberating" && <DeliberationScene />}
      {x.status === "ruled" && (
        <>
          {x.round2.map((r) => (
            <ReplyCard key={`2-${r.member}`} r={replyToRead(r, refs)} sections={sections} lang={x.language} />
          ))}
          {x.ruling?.votes && <SeverityScale votes={x.ruling.votes} round2={x.round2} />}
          {x.ruling && <RulingCard ruling={rulingToRead(x.ruling, refs)} sections={sections} lang={x.language} />}
        </>
      )}
    </div>
  );
}

function RoundLabel({ n, text }: { n: number; text: string }) {
  return (
    <div className={styles.roundLabel}>
      <span>Round {n}</span>
      {text}
    </div>
  );
}

function Thinking({ members }: { members: PersonaId[] }) {
  return (
    <>
      {members.map((p) => (
        <div key={p} className={styles.msg} data-persona={p}>
          <CouncilAvatar persona={p} size={32} animate />
          <span className={styles.typing} aria-label={`${memberLabel(p)} is thinking`}>
            <i />
            <i />
            <i />
          </span>
        </div>
      ))}
    </>
  );
}

/* While the members rebut each other and the Chief Justice writes the ruling: the slow wait, so it gets a show. */
function DeliberationScene() {
  return (
    <div className={styles.deliberation}>
      <CouncilFight />
      <p className={styles.deliberationNote}>The members are answering each other. The Chief Justice will then write the ruling.</p>
    </div>
  );
}

function Cites({ ids, sections }: { ids: string[]; sections: Map<string, Section> }) {
  if (!ids.length) return null;
  return (
    <div className={styles.msgCites}>
      {ids.map((c) => {
        const s = sections.get(c);
        return s ? (
          <a key={c} href={s.url || undefined} target="_blank" rel="noreferrer" className={styles.citeChip} data-verdict="verified" title="Verified section · opens the official text">
            <Icon name="scale" size={13} />
            {citeLabel(s)}
            <Icon name="external" size={12} />
          </a>
        ) : (
          <code key={c} className={styles.citeChip}>
            {c}
          </code>
        );
      })}
    </div>
  );
}

/* The round-2 tag: said by the evidence gate in the backend, not by the member. */
function Stance({ r }: { r: CouncilReply }) {
  if (r.flip_basis === "evidence") {
    return (
      <span className={styles.stanceTag} data-basis="evidence">
        {r.changed_because?.clause_id ? "Moved on the contract text ✓" : "Moved on evidence ✓"}
      </span>
    );
  }
  if (r.flip_basis === "pressure") {
    return (
      <span className={styles.stanceTag} data-basis="pressure">
        Moved under pressure: not counted
      </span>
    );
  }
  if (r.restated) return <span className={styles.stanceTag}>Restated, no change</span>;
  return <span className={styles.stanceTag}>Kept position</span>;
}

/* The source of a revision: a contract clause, a verified section, or a section retrieved only for this deliberation. */
function Because({ because, sections }: { because: ChangedBecause; sections: Map<string, Section> }) {
  if (because.citation_id && because.verified) return <Cites ids={[because.citation_id]} sections={sections} />;
  if (because.clause_id) {
    return (
      <div className={styles.msgCites}>
        <span className={styles.citeChip}>
          <Icon name="file" size={13} />
          {because.label}
        </span>
      </div>
    );
  }
  return (
    <div className={styles.msgCites}>
      <a href={because.url || undefined} target="_blank" rel="noreferrer" className={styles.citeChip} title="Retrieved for this question · opens the official text">
        <Icon name="scale" size={13} />
        {because.label}
        <Icon name="external" size={12} />
      </a>
      <span className={styles.unverifiedNote}>Real text, but not checked against this risk by the four gates</span>
    </div>
  );
}

function ReplyCard({ r, sections, lang }: { r: CouncilReply; sections: Map<string, Section>; lang: CouncilLanguage }) {
  const because = r.changed_because;
  return (
    <article className={styles.msg} data-persona={r.member}>
      <span className={styles.msgAvatar}>
        <CouncilAvatar persona={r.member} size={32} />
      </span>
      <div className={styles.msgBody}>
        <div className={styles.msgMeta}>
          <span className={styles.metaAvatar}>
            <CouncilAvatar persona={r.member} size={24} />
          </span>
          <p className={styles.msgName}>
            {LENS[r.member]} <span>{FALLBACK[r.member].name}</span>
          </p>
          {r.round === 2 && r.responds_to && (
            <span className={styles.respondsTo}>
              <Icon name="cornerDownRight" size={13} />
              to {LENS[r.responds_to]}
            </span>
          )}
          {r.round === 2 && <Stance r={r} />}
          <span className={styles.confidence} data-level={r.confidence} title={CONFIDENCE_LABEL[r.confidence]}>
            <i />
            <i />
            <i />
            <span>{CONFIDENCE_LABEL[r.confidence]}</span>
          </span>
        </div>
        {r.position && (
          <p className={styles.msgPosition} lang={lang}>
            {r.flip_basis === "pressure" ? (
              <>
                <span className={styles.claimed}>Claimed:</span> <s>{r.position}</s>
              </>
            ) : (
              r.position
            )}
          </p>
        )}
        {r.flip_basis === "pressure" && r.flip_note && <p className={styles.flipNote}>{r.flip_note}. The first answer stands.</p>}
        <p className={styles.msgText} lang={lang}>
          {r.text}
        </p>
        {because && (
          <div className={styles.evidence}>
            <span className={styles.insetLabel}>What moved this member</span>
            <blockquote>{because.quote}</blockquote>
            <Because because={because} sections={sections} />
          </div>
        )}
        <Cites ids={r.citations.filter((c) => c !== because?.citation_id && sections.has(c))} sections={sections} />
      </div>
    </article>
  );
}

/* Where each vote counts, once round 2 is over: an avatar sits at the member's counted severity. A revision that failed
   the evidence gate leaves the avatar at round 1, with a faint ghost at the severity it claimed. */
const SCALE: Severity[] = ["low", "medium", "high", "critical"];

function SeverityScale({ votes, round2 }: { votes: CouncilVote[]; round2: CouncilReply[] }) {
  const rated = votes.filter((v) => v.severity);
  if (rated.length < 2) return null; // no risk in focus: nothing was rated
  const ghosts = rated.flatMap((v) => {
    const claimed = round2.find((r) => r.member === v.member)?.severity;
    return v.flip_basis === "pressure" && claimed && claimed !== v.severity ? [{ member: v.member, from: v.severity as Severity, claimed }] : [];
  });
  const centre = (s: Severity) => (SCALE.indexOf(s) + 0.5) * 25;
  return (
    <section className={styles.sevScale} aria-label="Counted severity">
      <span className={styles.insetLabel}>Counted severity</span>
      <div className={styles.sevBands}>
        {ghosts.map((g) => (
          <span
            key={g.member}
            className={styles.sevLink}
            aria-hidden="true"
            style={{ left: `${Math.min(centre(g.from), centre(g.claimed))}%`, width: `${Math.abs(centre(g.from) - centre(g.claimed))}%` }}
          />
        ))}
        {SCALE.map((s) => (
          <div key={s} className={styles.sevBand} data-sev={s}>
            <span className={styles.sevBandLabel}>{SEVERITY_LABEL[s]}</span>
            <span className={styles.sevMarks}>
              {rated
                .filter((v) => v.severity === s)
                .map((v) => (
                  <span key={v.member} className={styles.sevMark} title={`${memberLabel(v.member)}: ${SEVERITY_LABEL[s]}`}>
                    <CouncilAvatar persona={v.member} size={32} />
                  </span>
                ))}
              {ghosts
                .filter((g) => g.claimed === s)
                .map((g) => (
                  <span key={g.member} className={styles.sevGhost} aria-hidden="true" title={`${memberLabel(g.member)} claimed ${SEVERITY_LABEL[s]}: not counted`}>
                    <CouncilAvatar persona={g.member} size={32} />
                  </span>
                ))}
            </span>
          </div>
        ))}
      </div>
      {ghosts.map((g) => (
        <p key={g.member} className={styles.sevNote}>
          {memberLabel(g.member)} claimed {SEVERITY_LABEL[g.claimed].toLowerCase()} with no new law, so the vote stays at {SEVERITY_LABEL[g.from].toLowerCase()}.
        </p>
      ))}
    </section>
  );
}

/* "2 High · 1 Medium": counted by the backend from the votes that stand, most severe first */
function tallyOf(votes: CouncilVote[]) {
  return [...SCALE]
    .reverse()
    .map((s) => ({ s, n: votes.filter((v) => v.severity === s).length }))
    .filter((x) => x.n)
    .map((x) => `${x.n} ${SEVERITY_LABEL[x.s]}`)
    .join(" · ");
}

function RulingCard({ ruling, sections, lang }: { ruling: CouncilRuling; sections: Map<string, Section>; lang: CouncilLanguage }) {
  const [copied, setCopied] = useState(false);
  const a = AGREEMENT[ruling.agreement];
  const tally = tallyOf(ruling.votes ?? []);
  const copy = async () => {
    const lines = [
      `Council ruling (${a.label})`,
      ruling.consensus,
      ...(tally ? [`Counted severity: ${tally}`] : []),
      ...ruling.disagreements.map((d) => `In dispute: ${d.point}`),
      `Next step: ${ruling.next_step}`,
    ];
    if (!(await copyText(lines.join("\n")))) return;
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };
  return (
    <section className={styles.ruling} data-agreement={ruling.agreement} aria-label="The Chief Justice's ruling">
      <header className={styles.rulingHead}>
        <span className={styles.rulingSeal} aria-hidden="true">
          <Icon name="gavel" size={18} />
        </span>
        <span className={styles.rulingTitle}>
          <b>The council&apos;s ruling</b>
          <span>Written by the Chief Justice from both rounds</span>
        </span>
        <span className={styles.agreement} data-agreement={ruling.agreement} title={a.detail}>
          <span className={styles.agreementDots} aria-hidden="true">
            {[0, 1, 2].map((i) => (
              <i key={i} data-on={i < a.votes} />
            ))}
          </span>
          {a.label}
        </span>
      </header>

      <p className={styles.rulingConsensus} lang={lang}>
        {ruling.consensus}
      </p>

      {tally && (
        <p className={styles.rulingTally}>
          <b>Counted severity</b> {tally}
        </p>
      )}

      {ruling.disagreements.length > 0 && (
        <div className={styles.rulingBlock}>
          <span className={styles.insetLabel}>Still in dispute</span>
          <ul className={styles.disputes}>
            {ruling.disagreements.map((d) => (
              <li key={d.point}>
                <span className={styles.disputeWho}>
                  {d.members.map((m) => (
                    <CouncilAvatar key={m} persona={m} size={20} />
                  ))}
                </span>
                <span lang={lang}>{d.point}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className={styles.nextStep}>
        <Icon name="arrowRight" size={16} />
        <span>
          <b>Next step</b>
          <span lang={lang}>{ruling.next_step}</span>
        </span>
      </div>

      <Cites ids={ruling.citations} sections={sections} />

      <footer className={styles.rulingFoot}>
        {ruling.model && <code className={styles.judgeModel}>Chief Justice · {ruling.model}</code>}
        <button type="button" className={styles.linkBtn} onClick={() => void copy()}>
          <Icon name={copied ? "check" : "copy"} size={14} />
          {copied ? "Copied" : "Copy ruling"}
        </button>
      </footer>
    </section>
  );
}
