/**
 * The Bangla voice itself (spec 39): a sentence's numbers in (bangla.ts, toIds), an MP3 out. It runs in the web server and
 * in the recorder, never in the browser. The model and where it comes from: web/voice/README.md.
 */

import { existsSync } from "node:fs";
import { join } from "node:path";
import { Mp3Encoder } from "@breezystack/lamejs";
import type { InferenceSession } from "onnxruntime-node";

const RATE = 22050;
const KBPS = 48;
/** the loudness each sentence is brought to (root mean square; 1 is full scale). The voice's own is 0.12 to 0.14. */
const LOUDNESS = 0.15;
const MODEL = join(process.cwd(), "voice", "bn-vits.onnx");
/** how freely the voice varies, its speed, and how freely its rhythm varies. Published with 0.667, 1 and 1; calmer, it is understood better. */
const SCALES = [0.4, 1, 0.7];
/** samples: the model counts the length of a character in these */
const FRAME = 256;

/** False until the model file is there (it is made by voice/export.py): Listen then uses the device's own voice. */
export const hasVoice = () => existsSync(MODEL);

let session: Promise<InferenceSession> | null = null;
function voice(): Promise<InferenceSession> {
  if (!session) {
    session = import("onnxruntime-node").then((ort) => ort.InferenceSession.create(MODEL, { intraOpNumThreads: 1, interOpNumThreads: 1, enableCpuMemArena: false }));
    session.catch(() => (session = null)); // the next request tries again
  }
  return session;
}

let last: Promise<unknown> = Promise.resolve();
/** One sentence at a time: two at once take twice the memory and neither is ready sooner. */
function inTurn<T>(work: () => Promise<T>): Promise<T> {
  const mine = last.then(work, work);
  last = mine.catch(() => {});
  return mine;
}

/** `lead`: how many of the numbers are the lead-in. `pause`: the silence after the sentence, in seconds. */
export async function speak({ ids, lead }: { ids: number[]; lead: number }, pause: number): Promise<Uint8Array<ArrayBuffer>> {
  const [ort, s] = await Promise.all([import("onnxruntime-node"), voice()]);
  const wave = await inTurn(async () => {
    const out = await s.run({
      input: new ort.Tensor("int64", BigInt64Array.from(ids, BigInt), [1, ids.length]),
      input_lengths: new ort.Tensor("int64", BigInt64Array.of(BigInt(ids.length)), [1]),
      scales: new ort.Tensor("float32", Float32Array.from(SCALES), [3]),
    });
    return withoutLead(out.output.data as Float32Array, out.lengths.data as Float32Array, lead);
  });
  return toMp3(polish(wave, pause));
}

/** The sentence without its lead-in: from the quietest hundredth of a second in the tenth before it begins. */
export function withoutLead(wave: Float32Array, lengths: Float32Array, lead: number): Float32Array {
  const begin = lengths.subarray(0, lead).reduce((sum, n) => sum + n, 0) * FRAME;
  const step = Math.round(RATE / 100);
  let from = 0;
  let least = Infinity;
  for (let i = Math.max(0, begin - 10 * step); i + step <= begin; i += step) {
    const power = wave.subarray(i, i + step).reduce((sum, x) => sum + x ** 2, 0);
    if (power < least) [from, least] = [i, power];
  }
  return wave.subarray(from);
}

/** The model's own silence cut from both ends, every sentence about equally loud, no click, and then the pause. */
export function polish(wave: Float32Array, pause: number): Int16Array {
  let peak = 0;
  for (const x of wave) peak = Math.max(peak, Math.abs(x));
  if (!(peak > 0.001)) throw new Error("the voice made no sound");
  const quiet = peak * 0.015;
  let from = 0;
  let to = wave.length;
  while (Math.abs(wave[from]) < quiet) from++;
  while (Math.abs(wave[to - 1]) < quiet) to--;
  let power = 0;
  for (let i = from; i < to; i++) power += wave[i] ** 2;
  const gain = Math.min(LOUDNESS / Math.sqrt(power / (to - from)), 0.95 / peak);
  const edge = Math.round(RATE * 0.04); // a soft first or last sound may lie below `quiet`
  from = Math.max(0, from - edge);
  to = Math.min(wave.length, to + edge);
  const out = new Int16Array(to - from + Math.round(RATE * pause));
  for (let i = 0; i < to - from; i++) {
    const fade = Math.min(1, (i * 4) / edge, ((to - from - i) * 4) / edge);
    out[i] = Math.round(wave[from + i] * gain * fade * 32767);
  }
  return out;
}

function toMp3(pcm: Int16Array): Uint8Array<ArrayBuffer> {
  const encoder = new Mp3Encoder(1, RATE, KBPS);
  const parts: Uint8Array[] = [];
  for (let i = 0; i < pcm.length; i += 1152) parts.push(new Uint8Array(encoder.encodeBuffer(pcm.subarray(i, i + 1152))));
  parts.push(new Uint8Array(encoder.flush()));
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}
