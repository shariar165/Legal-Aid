"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type LawChange } from "./api";

/** The law changes flagged on a finished job (spec 32). Empty while `alerts.enabled` is off, or on any error:
    an alert that cannot load never blocks the result. */
export function useLawChanges(jobId: string | null | undefined) {
  const [changes, setChanges] = useState<LawChange[]>([]);

  const refresh = useCallback(async () => {
    if (!jobId) return;
    try {
      const st = await api.status(jobId);
      setChanges(st.law_changed ?? []);
    } catch {
      setChanges([]);
    }
  }, [jobId]);

  useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    api
      .status(jobId)
      .then((st) => !cancelled && setChanges(st.law_changed ?? []))
      .catch(() => !cancelled && setChanges([]));
    return () => {
      cancelled = true;
    };
  }, [jobId]);

  return { changes, refresh };
}
