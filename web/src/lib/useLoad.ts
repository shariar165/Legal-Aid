"use client";

import { useCallback, useEffect, useEffectEvent, useState } from "react";
import { serverAway, WAKE_PAUSES } from "./api";

/** waking: no answer yet, still asking · down: gave up, or the server refused */
export type LoadState = "loading" | "waking" | "down" | "ready";

/** an answer slower than this is worth a line on the screen */
const SLOW_MS = 2500;

/**
 * Load what a page needs, and keep asking while the server wakes up (spec 36): Railway's free plan puts it to sleep
 * when idle, and the first request can fail or take seconds. After about a minute the state is "down"; `retry` starts
 * again, and so does the browser coming back online. `onData` gets each fresh answer, never one kept from an earlier
 * visit of the page.
 */
export function useLoad<T>(load: () => Promise<T>, onData?: (data: T) => void) {
  const [data, setData] = useState<T | null>(null);
  const [state, setState] = useState<LoadState>("loading");
  const [round, setRound] = useState(0);
  const ask = useEffectEvent(load);
  const arrived = useEffectEvent((d: T) => {
    setData(d);
    setState("ready");
    onData?.(d);
  });

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let again: (() => void) | null = null;
    const slow = setTimeout(() => setState((s) => (s === "loading" ? "waking" : s)), SLOW_MS);
    const attempt = (n: number) => {
      again = null;
      ask().then(
        (d) => {
          if (!live) return;
          clearTimeout(slow);
          arrived(d);
        },
        (e) => {
          if (!live) return;
          const more = serverAway(e) && n < WAKE_PAUSES.length;
          setState(more ? "waking" : "down");
          again = () => {
            clearTimeout(timer);
            setState("waking");
            attempt(more ? n + 1 : 0);
          };
          if (more) timer = setTimeout(again, WAKE_PAUSES[n]);
        },
      );
    };
    attempt(0);
    const onOnline = () => again?.();
    window.addEventListener("online", onOnline);
    return () => {
      live = false;
      clearTimeout(slow);
      clearTimeout(timer);
      window.removeEventListener("online", onOnline);
    };
  }, [round]);

  const retry = useCallback(() => {
    setState("waking");
    setRound((r) => r + 1);
  }, []);

  return { data, state, retry };
}
