import type { LoadState } from "@/lib/useLoad";
import s from "./docs.module.css";

/** Why a live block of /docs is still empty (spec 36): it is loading, the server is waking up, or it did not answer. */
export function ServerNotice({ state, onRetry, loading }: { state: LoadState; onRetry: () => void; loading: string }) {
  if (state === "down") {
    return (
      <div className={s.notice} role="status">
        The server did not answer, so this part is empty. The rest of the page does not need it.
        <button type="button" className={s.retry} onClick={onRetry}>
          Try again
        </button>
      </div>
    );
  }
  return (
    <div className={s.liveHead} role="status">
      <i className={`${s.dot} ${s.dotOff}`} aria-hidden /> {state === "waking" ? "The server is waking up. This can take up to a minute." : loading}
    </div>
  );
}
