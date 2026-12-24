"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { STRINGS, type L10n, type Lang } from "@/lib/citizen/i18n";
import { CITIZEN_LANG_KEY, usePref } from "@/lib/prefs";
import { useSpeech } from "@/lib/citizen/useSpeech";
import { api } from "@/lib/api";
import { useAnalysis } from "@/lib/useAnalysis";
import { AnalyzingScreen } from "./AnalyzingScreen";
import { HomeScreen } from "./HomeScreen";
import { ResultScreen } from "./ResultScreen";
import { SamplesScreen } from "./SamplesScreen";
import styles from "./citizen.module.css";

const LANGS = ["bn", "en"] as const;

type Screen = "home" | "samples" | "analyzing" | "result";

/* Every screen is a step in the browser's history, so the phone's Back button goes one screen back instead of leaving
   the site (spec 36): / is home, /#samples the samples, /#run a run that has no id yet, and /r/<id> a run and its result
   (?s=<sample> for a sample, so it can be run again). pushState and replaceState keep this page mounted: Next syncs its
   router with the native history API (spec 28). */
const SAMPLES_PATH = "/#samples";
const resultPath = (id: string, sampleId?: string) => `/r/${id}${sampleId ? `?s=${encodeURIComponent(sampleId)}` : ""}`;
const runInAddress = () => window.location.pathname.match(/^\/r\/([^/]+)/)?.[1] ?? null;

/** how many of the history's entries this visit added: the app's own back button steps back through them only */
const depth = () => Number((window.history.state as { jukti?: number } | null)?.jukti ?? 0);

function visit(path: string, how: "push" | "replace") {
  if (how === "push") window.history.pushState({ jukti: depth() + 1 }, "", path);
  else window.history.replaceState({ jukti: depth() }, "", path);
}

/** `jobId`: opened from a /r/<id> link, so take that job up instead of starting at home. */
export function CitizenApp({ jobId }: { jobId?: string }) {
  // Bangla on a first visit; a choice of English is remembered on this device (spec 29 step 1.2)
  const [lang, setLang] = usePref<Lang>(CITIZEN_LANG_KEY, LANGS, "bn");
  const [screen, setScreen] = useState<Screen>(jobId ? "analyzing" : "home");
  const [sampleTitle, setSampleTitle] = useState<L10n | null>(null);
  // home after the samples screen: focus goes back to "সব নমুনা দেখুন" (spec 33 step 0.3)
  const [fromSamples, setFromSamples] = useState(false);
  const speech = useSpeech();
  const { stop } = speech;
  const analysis = useAnalysis();
  // a finished result opened from its link shows at once; a run started here opens it after "Opening the result…"
  const openedFromLink = useRef(Boolean(jobId));

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    if (openedFromLink.current && analysis.result && screen === "analyzing") {
      openedFromLink.current = false;
      setScreen("result");
    }
  }, [analysis.result, screen]);

  const go = (next: Screen) => {
    stop();
    setFromSamples(next === "home" && screen === "samples");
    setScreen(next);
  };

  /** Show what the address names: on the first load, after Back or Forward, and when this page is shown again. */
  const sync = useEffectEvent(() => {
    const id = runInAddress();
    if (id) {
      if (id === analysis.jobId && analysis.result) return screen === "result" ? undefined : go("result");
      openedFromLink.current = true;
      analysis.resume(id);
      go("analyzing");
    } else {
      const next = window.location.hash === "#samples" ? "samples" : "home";
      if (next === screen) return;
      analysis.reset();
      go(next);
    }
  });
  useEffect(() => {
    let live = true;
    const onPop = () => {
      if (live) sync();
    };
    queueMicrotask(onPop); // the address of this showing, once the page is up
    window.addEventListener("popstate", onPop);
    return () => {
      live = false;
      window.removeEventListener("popstate", onPop);
    };
  }, []);

  const changeLang = (next: Lang) => {
    stop();
    setLang(next);
  };

  const last = useRef<Parameters<typeof analysis.start>[0] | null>(null);
  const run = (input: Parameters<typeof analysis.start>[0]) => {
    last.current = input;
    openedFromLink.current = false;
    if ("file" in input) setSampleTitle(null);
    // a run started from another run's error screen takes that run's place in the history
    visit("/#run", screen === "analyzing" ? "replace" : "push");
    go("analyzing");
    void analysis.start(input).then((id) => id && visit(resultPath(id, "sampleId" in input ? input.sampleId : undefined), "replace"));
  };

  /** leave this run for another screen, in its place in the history */
  const leaveTo = (next: "home" | "samples") => {
    analysis.reset();
    visit(next === "home" ? "/" : SAMPLES_PATH, "replace");
    go(next);
  };

  /** the app's own back button: the screen before this one, or home when the visit began here (a result's link) */
  const back = () => {
    if (depth() > 0) window.history.back();
    else leaveTo("home");
  };

  const runSample = (sampleId: string, title: L10n | null) => {
    setSampleTitle(title);
    run({ sampleId });
  };

  // /?try=<id> starts a sample from a link (README's "For judges" rows); an unknown id leaves home as it is
  const tried = useRef(false);
  useEffect(() => {
    if (jobId || tried.current) return;
    tried.current = true;
    const id = new URLSearchParams(window.location.search).get("try");
    if (!id) return;
    visit("/", "replace"); // Back from the run shows home, and a refresh does not start it again
    api
      .samples()
      .then((list) => {
        const s = list.find((x) => x.id === id && x.surfaces.includes("citizen"));
        if (s) runSample(s.id, s.title);
      })
      .catch(() => {});
    // runs once, on the first load of the page
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // the link's job is not this device's, was purged after 7 days, or is gone: say so, offer to run it again
  const gone = analysis.status === "error" && analysis.errorCode === "not_found" && screen === "analyzing";
  if (gone) {
    const sample = new URLSearchParams(window.location.search).get("s");
    return (
      <main className={styles.app}>
        <div className={styles.screen}>
          <div className={styles.analyzingBody}>
            <div className={styles.intro}>
              <h1 className={styles.h2}>{STRINGS.gone.title[lang]}</h1>
              <p className={styles.subtle}>{STRINGS.gone.body[lang]}</p>
            </div>
            <div className={styles.nextArea}>
              {sample && (
                <button type="button" className={styles.btnMain} onClick={() => run({ sampleId: sample })}>
                  {STRINGS.gone.rerun[lang]}
                </button>
              )}
              <button type="button" className={sample ? styles.btnOutline : styles.btnMain} onClick={() => leaveTo("home")}>
                {STRINGS.gone.home[lang]}
              </button>
            </div>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main className={styles.app}>
      {screen === "home" && (
        <HomeScreen
          lang={lang}
          onLangChange={changeLang}
          speech={speech}
          onFile={(file, destination, policy) => {
            if (!file) return;
            run({ file, destination, policy });
          }}
          onSample={runSample}
          onAllSamples={() => {
            visit(SAMPLES_PATH, "push");
            go("samples");
          }}
          focusAll={fromSamples}
        />
      )}
      {screen === "samples" && (
        <SamplesScreen lang={lang} onLangChange={changeLang} onSample={runSample} onBack={back} />
      )}
      {screen === "analyzing" && (
        <AnalyzingScreen
          lang={lang}
          analysis={analysis}
          sampleTitle={sampleTitle}
          onResult={() => go("result")}
          onBack={back}
          onAgain={() => (last.current ? run(last.current) : back())}
          onPhoto={(file) => run({ file })}
          onSample={() => leaveTo("samples")}
        />
      )}
      {screen === "result" && analysis.result && (
        <ResultScreen lang={lang} result={analysis.result} speech={speech} reload={analysis.reload} onBack={back} />
      )}
    </main>
  );
}
