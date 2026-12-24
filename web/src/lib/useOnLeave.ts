"use client";

import { useEffectEvent, useLayoutEffect } from "react";

/**
 * Run `reset` as the page is left (spec 36). Cache Components keep a visited page alive and show it again with the
 * state it was left with: a button still on "Starting…", an open menu, a typed password. The cleanup runs as the page
 * is hidden, so it comes back clean (Next's guide "Preserving UI state").
 */
export function useOnLeave(reset: () => void) {
  const onLeave = useEffectEvent(reset);
  useLayoutEffect(() => () => onLeave(), []);
}
