import { STRINGS, type Lang } from "@/lib/citizen/i18n";
import type { useSpeech } from "@/lib/citizen/useSpeech";
import styles from "./citizen.module.css";

/** The line under the Listen button `id`: its voice is on the way, is made by a computer (spec 39), or can't be had (spec 28). */
export function VoiceNote({ id, lang, speech }: { id: string; lang: Lang; speech: ReturnType<typeof useSpeech> }) {
  const T = STRINGS.voice;
  if (speech.playingId === id && !speech.waiting) return <p className={styles.voiceNote}>{T.synthetic[lang]}</p>;
  if (speech.playingId !== id && speech.noVoice !== id) return null;
  return (
    <p className={styles.voiceNote} role="status">
      {(speech.waiting ? T.waiting : T.none)[lang]}
    </p>
  );
}
