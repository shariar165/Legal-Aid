"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, sendAwake, serverAway, type AnalysisResult, type TraceEvent } from "./api";
import { asErrorCode, errorCodeOf, type ErrorCode } from "./errors";
import { isImage, readPhoto } from "./citizen/browserOcr";

export type StepId = "read" | "redact" | "match" | "verify";
export const STEP_ORDER: StepId[] = ["read", "redact", "match", "verify"];

export interface OcrCheck {
  field: "salary";
  currency: string;
  value: string;
  confidence: number;
}

export type JobStatus = "idle" | "starting" | "running" | "waiting" | "done" | "error";

export interface AnalysisState {
  jobId: string | null;
  name: string | null;
  status: JobStatus;
  stepsDone: StepId[];
  events: TraceEvent[];
  ocrCheck: OcrCheck | null;
  confirmed: boolean;
  result: AnalysisResult | null;
  error: string | null;
  /** what the screens say about `error` (spec 29 step 1.4); `error` keeps the raw text for the details */
  errorCode: ErrorCode | null;
  /** 0..1 while the photo is being read on the device (spec 28); null otherwise */
  deviceOcr: number | null;
  /** when the latest event arrived (ms, this device's clock): the Case Room's elapsed time runs on from it (spec 34.7) */
  lastAt: number | null;
  /** nobody answers right now, still trying: the server is waking up, or a running job's connection dropped (spec 36) */
  trouble: "waking" | "reconnecting" | null;
}

const INITIAL: AnalysisState = {
  jobId: null,
  name: null,
  status: "idle",
  stepsDone: [],
  events: [],
  ocrCheck: null,
  confirmed: false,
  result: null,
  error: null,
  lastAt: null,
  errorCode: null,
  deviceOcr: null,
  trouble: null,
};

/** Whether the server reads new photos itself; asked until it answers once. No answer is an error, never a guess:
 *  a photo must not be sent to a server that was only asleep (spec 28: it stays on the device). */
let serverOcr: Promise<boolean> | null = null;
function serverReadsPhotos() {
  if (!serverOcr) {
    serverOcr = api.health().then((h) => h.ocr !== false);
    serverOcr.catch(() => (serverOcr = null));
  }
  return serverOcr;
}

/** Upload a document, with the employer's own policy if one was added. On a server without OCR a photo is read here
 *  and only its text is sent (spec 28): the contract as lines with their confidence, a policy as a text file. */
export async function submitFile(file: File, destination: string | null | undefined, policy: File | null | undefined, onOcr: (progress: number | null) => void) {
  if (![file, policy].some((f) => f && isImage(f)) || (await serverReadsPhotos())) return api.analyzeFile(file, destination, policy);
  const read = async (photo: File) => {
    onOcr(0);
    const lines = await readPhoto(photo, onOcr);
    onOcr(null);
    return lines;
  };
  const lines = isImage(file) ? await read(file) : null;
  const paper =
    policy && isImage(policy) ? new File([(await read(policy)).map((l) => l.text).join("\n")], `${policy.name}.txt`, { type: "text/plain" }) : policy;
  return lines ? api.analyzeOcrLines(lines, file.name, destination, paper) : api.analyzeFile(file, destination, paper);
}

/** a job that nobody answers for is asked about again this often, for about this many tries (half a minute) */
const RETRY_MS = 2000;
const TRIES = 15;

/**
 * Runs one analysis job: starts it, follows the agent trace over SSE, surfaces the
 * human salary check, and loads the final result. Pass `jobId` to attach to an
 * existing job (e.g. the Counsel page opened from a link).
 */
export function useAnalysis(existingJobId?: string) {
  const [state, setState] = useState<AnalysisState>(INITIAL);
  const source = useRef<EventSource | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  // bumped whenever another job takes the screen or the page is left, so an answer that arrives late is dropped
  const turn = useRef(0);

  const close = () => {
    turn.current++;
    clearTimeout(timer.current);
    source.current?.close();
    source.current = null;
  };

  /** Take over a job: `check` asks how it stands first, `follow` goes straight to its stream. */
  const attach = useCallback((jobId: string, first: "check" | "follow" = "check") => {
    close();
    const mine = turn.current;
    const live = () => turn.current === mine;
    const fail = (error: string, errorCode: ErrorCode) =>
      setState((s) =>
        errorCode === "offline" && s.result
          ? { ...s, status: "done", trouble: null } // a result already on screen stays; only its refresh failed
          : { ...s, status: "error", trouble: null, result: null, error, errorCode },
      );

    /** `load`, asked again while nobody answers; anything else that goes wrong ends on the error screen */
    function persist<T>(load: () => Promise<T>, done: (value: T) => void, tries = TRIES) {
      load().then(
        (value) => live() && done(value),
        (e) => {
          if (!live()) return;
          if (!serverAway(e)) return fail((e as Error).message, errorCodeOf(e));
          if (!tries) return fail("offline", "offline");
          setState((s) => ({ ...s, trouble: "reconnecting" }));
          timer.current = setTimeout(() => persist(load, done, tries - 1), RETRY_MS);
        },
      );
    }

    const loadResult = () =>
      persist(
        () => api.result(jobId),
        (result) => setState((s) => ({ ...s, status: "done", trouble: null, result, stepsDone: STEP_ORDER })),
      );

    const check = () =>
      persist(
        () => api.status(jobId),
        (st) => {
          if (st.status === "error") return fail(st.error ?? "Analysis failed", asErrorCode(st.error_code) ?? "failed");
          setState((s) => ({ ...s, jobId, status: st.status === "done" ? "running" : (st.status as JobStatus), error: null, errorCode: null }));
          if (st.status === "done") loadResult();
          else follow();
        },
      );

    function follow() {
      const es = new EventSource(api.eventsUrl(jobId), { withCredentials: true });
      source.current = es;
      let fresh = true; // the server replays the trace from its start on every connection
      es.addEventListener("trace", (msg) => {
        const ev = JSON.parse((msg as MessageEvent).data) as TraceEvent;
        const restart = fresh;
        fresh = false;
        const at = Date.now();
        setState((s) => {
          const next = { ...s, trouble: null, events: restart ? [ev] : [...s.events, ev], lastAt: at };
          if (ev.type === "step") next.stepsDone = Array.from(new Set([...s.stepsDone, ev.data.step as StepId]));
          if (ev.type === "ocr_check") {
            next.ocrCheck = ev.data as unknown as OcrCheck;
            next.status = "waiting";
          }
          if (ev.type === "agent_start" && s.status === "waiting" && ev.agent === "Wage Calculator") {
            next.status = "running";
            if (!s.confirmed) next.ocrCheck = null; // it went on without an answer from this screen: too late to ask
          }
          if (ev.type === "error") {
            next.status = "error";
            next.error = ev.message;
            next.errorCode = asErrorCode(ev.data?.code as string | undefined) ?? "failed";
          }
          return next;
        });
      });
      es.addEventListener("end", (msg) => {
        es.close();
        source.current = null;
        const end = JSON.parse((msg as MessageEvent).data) as { status: string; error: string | null; code?: string | null };
        if (end.status === "done") loadResult();
        else fail(end.error ?? "Analysis failed", asErrorCode(end.code) ?? "failed");
      });
      es.onerror = () => {
        // The stream closes normally after "end"; otherwise ask how the job stands, and follow it again if it runs on.
        if (source.current !== es) return;
        es.close();
        source.current = null;
        setState((s) => ({ ...s, trouble: "reconnecting" }));
        timer.current = setTimeout(check, 500);
      };
    }

    if (first === "follow") follow();
    else check();
  }, []);

  const start = useCallback(
    async (input: { file: File; destination?: string | null; policy?: File | null } | { sampleId: string }) => {
      close();
      const mine = turn.current;
      setState({ ...INITIAL, status: "starting", name: "file" in input ? input.file.name : input.sampleId });
      try {
        const job = await sendAwake(
          () =>
            "file" in input
              ? submitFile(input.file, input.destination, input.policy, (deviceOcr) => turn.current === mine && setState((s) => ({ ...s, deviceOcr })))
              : api.analyzeSample(input.sampleId),
          () => turn.current === mine && setState((s) => ({ ...s, trouble: "waking" })),
        );
        if (turn.current !== mine) return null; // left, or another run began
        setState((s) => ({ ...s, jobId: job.job_id, name: job.name, status: "running", trouble: null }));
        attach(job.job_id, "follow");
        return job.job_id;
      } catch (e) {
        if (turn.current !== mine) return null;
        const errorCode = errorCodeOf(e);
        setState((s) => ({ ...s, status: "error", deviceOcr: null, trouble: null, error: (e as Error).message, errorCode }));
        return null;
      }
    },
    [attach],
  );

  const confirm = useCallback(
    async (value: string) => {
      if (!state.jobId) return;
      await api.confirm(state.jobId, value);
      setState((s) => ({ ...s, confirmed: true, status: s.status === "waiting" ? "running" : s.status }));
    },
    [state.jobId],
  );

  /** Refetch the saved result, after a change made on the server (promises, term, verification). */
  const reload = useCallback(async () => {
    if (!state.jobId) return;
    const result = await api.result(state.jobId);
    setState((s) => ({ ...s, result }));
  }, [state.jobId]);

  const reset = useCallback(() => {
    close();
    setState(INITIAL);
  }, []);

  /** Go back to a job: after "the server can't be reached", or when its address is opened again. */
  const resume = useCallback(
    (jobId: string) => {
      setState((s) => ({ ...(s.jobId === jobId ? s : INITIAL), jobId, status: "running", error: null, errorCode: null }));
      attach(jobId);
    },
    [attach],
  );

  useEffect(() => {
    if (existingJobId) attach(existingJobId);
  }, [existingJobId, attach]);

  useEffect(() => close, []);

  return { ...state, start, confirm, reset, reload, resume };
}
