"use client";

import { api, type Me } from "./api";
import { useLoad } from "./useLoad";

/**
 * Who the backend says this browser is: nobody, a guest (this device only) or a signed-in
 * account. `me` is null until the first answer; `offline` means the backend has not answered
 * (it may be waking up, and is still asked), so callers should not treat it as "signed out".
 *
 * Act on the session (redirects) in `onSession`, not on `me`: with Cache Components a visited
 * route is kept alive and re-shown later, so `me` can be a stale answer from that earlier
 * visit. `onSession` only ever receives the answer of the check made for this showing.
 */
export function useSession(onSession?: (me: Me) => void) {
  const { data: me, state } = useLoad(api.me, onSession);
  return { me, offline: state === "waking" || state === "down" };
}

/** Only same-site paths are accepted as a post-login destination (no open redirects). */
export function safeNext(next: string | null, fallback = "/counsel") {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : fallback;
}
