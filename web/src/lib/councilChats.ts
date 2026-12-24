/* The Council chat of each analysis, kept for this browser tab (spec 36): a refresh or a second visit brings it back,
   and closing the tab forgets it. Signing out, or deleting an analysis, clears it at once. Storage can throw (private
   mode) or be full: the chat then lasts as long as the page, as before. */

const PREFIX = "jukti-council-";

export function readChat<T>(jobId: string): T[] {
  try {
    const saved: unknown = JSON.parse(sessionStorage.getItem(PREFIX + jobId) ?? "[]");
    return Array.isArray(saved) ? (saved as T[]) : [];
  } catch {
    return [];
  }
}

export function saveChat(jobId: string, chat: unknown[]) {
  try {
    if (chat.length) sessionStorage.setItem(PREFIX + jobId, JSON.stringify(chat));
    else sessionStorage.removeItem(PREFIX + jobId);
  } catch {
    /* kept in memory only */
  }
}

/** Forget one analysis's chat, or all of them. */
export function forgetChats(jobId?: string) {
  try {
    const keys = jobId ? [PREFIX + jobId] : Object.keys(sessionStorage).filter((k) => k.startsWith(PREFIX));
    for (const k of keys) sessionStorage.removeItem(k);
  } catch {
    /* nothing was stored */
  }
}
