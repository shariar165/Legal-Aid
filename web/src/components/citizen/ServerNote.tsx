import { STRINGS, type Lang } from "@/lib/citizen/i18n";
import { ERROR_UI } from "@/lib/errors";
import type { LoadState } from "@/lib/useLoad";
import { Icon } from "@/components/shared/Icons";
import styles from "./citizen.module.css";

/** Why the samples are not here yet: the server is waking up, or it can't be reached, with a way to ask again (spec 36). */
export function ServerNote({ state, onRetry, lang }: { state: LoadState; onRetry: () => void; lang: Lang }) {
  if (state !== "waking" && state !== "down") return null;
  return (
    <div className={styles.serverNote} role="status">
      <p>
        <Icon name={state === "waking" ? "activity" : "alert"} size={18} strokeWidth={2.25} />
        {STRINGS.home[state === "waking" ? "waking" : "offline"][lang]}
      </p>
      {state === "down" && (
        <button type="button" className={styles.btnOutline} onClick={onRetry}>
          {ERROR_UI.retry[lang]}
        </button>
      )}
    </div>
  );
}
