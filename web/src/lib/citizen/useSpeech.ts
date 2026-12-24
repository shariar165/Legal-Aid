"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toPieces } from "@/lib/voice/bangla";
import { sayPieces, unlock, type Run } from "@/lib/voice/player";
import { SPEECH_LANG, type Lang } from "./i18n";

const TICK_MS = 200;
/** Rough speaking time per character, used to move the bar inside the chunk being spoken. */
const MS_PER_CHAR = 75;
/** Chrome stops a single utterance after about 15 s, so long text is spoken in sentence-sized chunks. */
const CHUNK_CHARS = 200;
/** A device that has said nothing after this long will not: some browsers fail without a word. */
const SILENT_MS = 4000;

/** Sentence-sized pieces (Bangla dari, . ? ! and line breaks), each at most CHUNK_CHARS, split at spaces if longer. */
export function chunkText(text: string): string[] {
  const sentences = text.split(/(?<=[।.!?])\s+|\n+/).map((s) => s.trim()).filter(Boolean);
  const chunks: string[] = [];
  for (const s of sentences) {
    let rest = s;
    while (rest.length > CHUNK_CHARS) {
      const cut = rest.lastIndexOf(" ", CHUNK_CHARS);
      const at = cut > CHUNK_CHARS / 2 ? cut : CHUNK_CHARS;
      chunks.push(rest.slice(0, at).trim());
      rest = rest.slice(at).trim();
    }
    const last = chunks[chunks.length - 1];
    if (last && last.length + rest.length + 1 <= CHUNK_CHARS) chunks[chunks.length - 1] = `${last} ${rest}`;
    else if (rest) chunks.push(rest);
  }
  return chunks;
}

/** A voice for `lang` ("bn-BD"): the exact locale first, then any voice of that language ("bn-IN" for Bangla). */
function pickVoice(voices: SpeechSynthesisVoice[], lang: string): SpeechSynthesisVoice | null {
  const norm = (l: string) => l.replace("_", "-").toLowerCase();
  const want = norm(lang);
  const base = want.split("-")[0];
  return voices.find((v) => norm(v.lang) === want) ?? voices.find((v) => norm(v.lang).split("-")[0] === base) ?? null;
}

const hasSynth = () => typeof window !== "undefined" && "speechSynthesis" in window;

/** The device's own voice, sentence by sentence. Resolves to false when it has none for the language. */
function sayOnDevice(voices: SpeechSynthesisVoice[], text: string, lang: string, { signal, onPct }: Run): Promise<boolean> {
  const list = voices.length || !hasSynth() ? voices : window.speechSynthesis.getVoices();
  const voice = pickVoice(list, lang);
  const chunks = chunkText(text);
  // An empty list can mean "not loaded yet" (some Android builds): try the language anyway and let onerror decide.
  // A loaded list without the language is a firm no.
  if (!hasSynth() || (!voice && list.length)) return Promise.resolve(false);
  if (!chunks.length) return Promise.resolve(true);
  return new Promise((resolve) => {
    const total = chunks.reduce((n, c) => n + c.length, 0);
    let index = 0;
    let doneChars = 0;
    let chunkStart = performance.now();
    let started = false;
    const timer = setInterval(() => {
      const inChunk = started ? Math.min(0.95, (performance.now() - chunkStart) / Math.max(1500, chunks[index]?.length * MS_PER_CHAR)) : 0;
      onPct(((doneChars + inChunk * (chunks[index]?.length ?? 0)) / total) * 100);
      if (!started && performance.now() - chunkStart > SILENT_MS) end(false);
    }, TICK_MS);
    const end = (spoke: boolean) => {
      clearInterval(timer);
      resolve(spoke);
    };
    signal.addEventListener("abort", () => end(true), { once: true });

    const speak = () => {
      const u = new SpeechSynthesisUtterance(chunks[index]);
      u.lang = voice?.lang ?? lang;
      if (voice) u.voice = voice;
      u.rate = 0.9;
      u.onstart = () => {
        started = true;
        chunkStart = performance.now();
      };
      u.onend = () => {
        if (signal.aborted) return;
        doneChars += chunks[index].length;
        index++;
        if (index < chunks.length) speak();
        else end(true);
      };
      u.onerror = (e) => {
        if (signal.aborted || e.error === "interrupted" || e.error === "canceled") return;
        end(started); // nothing was ever spoken: no usable voice
      };
      window.speechSynthesis.speak(u);
    };
    speak(); // for English still inside the click, which iOS Safari requires
  });
}

/**
 * Read text aloud. Bangla has a voice of its own (spec 39), so it no longer depends on what the phone has installed; the
 * device's voice reads English, and Bangla when ours can't be reached. When neither can, nothing pretends to play:
 * `noVoice` names the item that was asked for, so the UI can say so (spec 28).
 */
export function useSpeech() {
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [pct, setPct] = useState(0);
  const [waiting, setWaiting] = useState(false);
  const [noVoice, setNoVoice] = useState<string | null>(null);
  const run = useRef<AbortController | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const voices = useRef<SpeechSynthesisVoice[]>([]);

  useEffect(() => {
    if (!hasSynth()) return;
    const load = () => {
      voices.current = window.speechSynthesis.getVoices();
    };
    load();
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", load);
  }, []);

  const stop = useCallback(() => {
    run.current?.abort();
    run.current = null;
    audio.current?.pause();
    if (hasSynth()) window.speechSynthesis.cancel();
    setPlayingId(null);
    setPct(0);
    setWaiting(false);
    setNoVoice(null);
  }, []);

  /** Reads `lines` aloud, or stops them. `job`: the result they come from, when they do; `quickStart`: they are one long text. */
  const toggle = useCallback(
    async (id: string, lines: string[], lang: Lang, { job, quickStart }: { job?: string; quickStart?: boolean } = {}) => {
      const wasPlaying = playingId === id;
      stop();
      if (wasPlaying) return;
      const { signal } = (run.current = new AbortController());
      const now: Run = {
        signal,
        onPct: (p) => !signal.aborted && setPct((was) => Math.max(was, Math.min(99, p))),
        onWait: (w) => !signal.aborted && setWaiting(w),
      };
      setPlayingId(id);

      let rest = lines.map((line) => (/[.!?]$/.test(line) ? line : `${line}.`)).join(" ");
      if (lang === "bn") {
        const player = (audio.current ??= new Audio());
        unlock(player);
        const list = toPieces(lines, quickStart);
        const said = await sayPieces(player, list, job, now);
        rest = list.slice(said).map((p) => p.spoken).join(" ").normalize("NFC");
      }
      const spoke = !rest || signal.aborted || (await sayOnDevice(voices.current, rest, SPEECH_LANG[lang], now));
      if (signal.aborted) return;
      stop();
      if (!spoke) setNoVoice(id);
    },
    [playingId, stop],
  );

  // a hidden page (locked phone, other tab) stops speaking rather than talking on unseen
  useEffect(() => {
    const onHide = () => document.visibilityState === "hidden" && stop();
    document.addEventListener("visibilitychange", onHide);
    return () => document.removeEventListener("visibilitychange", onHide);
  }, [stop]);

  useEffect(() => stop, [stop]);

  return { playingId, pct, waiting, toggle, stop, noVoice };
}
