/** Plays Jukti's own Bangla voice in the page (spec 39): recordings, and for everything else the speaking route. */

import type { Piece } from "./bangla";
import recorded from "./recorded.json";

const RECORDED = new Set<string>(recorded);
/** Sentences fetched before they are needed. A result's first sentence is recorded, so the server has made the next by then. */
const AHEAD = 2;
/** A wait longer than this is shown. */
const WAIT_MS = 500;

/** A tenth of a second of silence. */
const SILENCE = `data:audio/wav;base64,UklGRkQDAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YSADAACA${"gICA".repeat(266)}gIA=`;

/** One press of a Listen button. `signal` ends it. */
export interface Run {
  signal: AbortSignal;
  onPct: (pct: number) => void;
  onWait: (waiting: boolean) => void;
}

/** A phone lets a page make sound only from inside a tap, and ours is fetched first: so the player starts, silent, in the tap. */
export function unlock(audio: HTMLAudioElement) {
  audio.onended = audio.onerror = audio.ontimeupdate = null;
  audio.src = SILENCE;
  audio.play().catch(() => {});
}

/** Says the pieces one after another. `job`: the result they belong to. Resolves to how many were said. */
export async function sayPieces(audio: HTMLAudioElement, list: Piece[], job: string | undefined, { signal, onPct, onWait }: Run): Promise<number> {
  const total = list.reduce((n, p) => n + p.spoken.length, 0);
  const files: Promise<string>[] = [];
  let said = 0;
  let letters = 0;
  try {
    for (const { spoken } of list) {
      while (files.length <= said + AHEAD && files.length < list.length) {
        const file = load(list[files.length], job, signal);
        file.catch(() => {}); // it is awaited, and handled, in its turn
        files.push(file);
      }
      const late = setTimeout(() => onWait(true), WAIT_MS);
      const url = await files[said].finally(() => {
        clearTimeout(late);
        onWait(false);
      });
      await play(audio, url, signal, (part) => onPct(((letters + part * spoken.length) / total) * 100));
      letters += spoken.length;
      said++;
    }
  } catch {
    // `said` tells how far it got
  }
  for (const file of files) file.then(URL.revokeObjectURL, () => {});
  return said;
}

async function load({ key }: Piece, job: string | undefined, signal: AbortSignal): Promise<string> {
  const isRecorded = RECORDED.has(key);
  if (!isRecorded && !job) throw new Error("not recorded, and no result to ask for it");
  const answer = await fetch(isRecorded ? `/voice/${key}.mp3` : `/speak/${job}/${key}`, { signal });
  if (!answer.ok) throw new Error(`the voice answered ${answer.status}`);
  return URL.createObjectURL(await answer.blob());
}

/** Plays one file to its end. Rejects when it can't be played, or when the run was ended. */
function play(audio: HTMLAudioElement, url: string, signal: AbortSignal, onPart: (part: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    signal.addEventListener("abort", () => reject(signal.reason), { once: true });
    audio.onended = () => resolve();
    audio.onerror = () => reject(audio.error);
    audio.ontimeupdate = () => audio.duration > 0 && onPart(audio.currentTime / audio.duration);
    audio.src = url;
    audio.play().catch(reject);
  });
}
