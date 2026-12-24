/**
 * Reads one sentence of a result aloud (spec 39). It runs on Vercel, not Railway: the voice needs more memory than the
 * backend's server has. The address names a result and one of its sentences, never a text, and the backend decides with the
 * visitor's own cookie whether the result is theirs. So nobody can have anything else spoken on the site's free quota.
 */

import { createHash } from "node:crypto";
import type { NextRequest } from "next/server";
import type { AnalysisResult } from "@/lib/api";
import { pauseAfter, toIds } from "@/lib/voice/bangla";
import { hasVoice, speak } from "@/lib/voice/engine";
import { sayable } from "@/lib/voice/script";

export const maxDuration = 60;

const BACKEND = process.env.AIN_INTERNAL_API || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const KEEP_RESULTS = 20;
const RESULT_MS = 10 * 60_000; // then the backend is asked again: a result the visitor deleted must go silent
const KEEP_AUDIO = 500; // about 40 KB each
const WAITING = 8; // sentences being made or waiting; more would outlast the visitor's patience
const HOUR_MS = 3_600_000;
const LETTERS_AN_HOUR = 12_000; // about 13 minutes of the 4 hours of computing a month that Vercel's free plan has

export async function GET(request: NextRequest, { params }: RouteContext<"/speak/[job]/[key]">) {
  const { job, key } = await params;
  if (!/^\w{1,64}$/.test(job) || !/^[a-z0-9]{14}$/.test(key)) return refuse(404);
  if (!hasVoice()) return refuse(503);
  const lines = await sentences(job, request.headers.get("cookie") ?? "");
  if (typeof lines === "number") return refuse(lines);
  const text = lines.get(key);
  if (!text) return refuse(404);
  const audio = await said(key, text);
  if (!audio) return refuse(429);
  return new Response(audio, { headers: { "Content-Type": "audio/mpeg", "Cache-Control": "no-store" } });
}

const refuse = (status: number) => new Response(null, { status, headers: { "Cache-Control": "no-store" } });

type Sentences = Map<string, string>;
const results = new Map<string, { at: number; lines: Promise<Sentences | number> }>();
/** Every sentence of the visitor's result by key, or the status to answer with. */
function sentences(job: string, cookie: string): Promise<Sentences | number> {
  const mine = createHash("sha256").update(`${job}\n${cookie}`).digest("base64url");
  const kept = results.get(mine);
  if (kept && Date.now() - kept.at < RESULT_MS) return kept.lines;
  const lines = ask(job, cookie);
  remember(results, mine, { at: Date.now(), lines }, KEEP_RESULTS);
  void lines.then((found) => typeof found === "number" && results.delete(mine));
  return lines;
}

async function ask(job: string, cookie: string): Promise<Sentences | number> {
  try {
    const answer = await fetch(`${BACKEND}/api/jobs/${job}/result`, { headers: { cookie }, cache: "no-store", signal: AbortSignal.timeout(20_000) });
    if (!answer.ok) return answer.status >= 500 ? 502 : 404;
    return sayable(((await answer.json()) as AnalysisResult).citizen);
  } catch {
    return 502;
  }
}

const made = new Map<string, Promise<Uint8Array<ArrayBuffer>>>();
let making = 0;
let hour = { since: 0, letters: 0 };
/** The sentence as an MP3, made once and kept; null when the voice has enough to do. */
async function said(key: string, text: string): Promise<Uint8Array<ArrayBuffer> | null> {
  const kept = made.get(key);
  if (kept) return kept;
  if (Date.now() - hour.since > HOUR_MS) hour = { since: Date.now(), letters: 0 };
  if (making >= WAITING || hour.letters + text.length > LETTERS_AN_HOUR) return null;
  hour.letters += text.length;
  making++;
  const audio = speak(toIds(text), pauseAfter(text)).finally(() => making--);
  remember(made, key, audio, KEEP_AUDIO);
  audio.catch(() => made.delete(key));
  return audio;
}

/** Keeps the newest `most` entries. */
function remember<T>(store: Map<string, T>, key: string, value: T, most: number) {
  store.delete(key);
  store.set(key, value);
  if (store.size > most) store.delete(store.keys().next().value!);
}
