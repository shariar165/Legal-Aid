"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { countStep, counterText, stepText } from "@/lib/citizen/counter";
import type { Lang } from "@/lib/citizen/i18n";
import styles from "./citizen.module.css";

/** one count-up tick: 13 → 38 takes about 16 ticks, so a step's jump counts up in well under a second */
const TICK_MS = 40;

interface Props {
  /** real progress, 0–100 (AnalyzingScreen's pct) */
  pct: number;
  /** the step running now, 0-based; STEPS.length once all are done */
  step: number;
  steps: number;
  lang: Lang;
  /** the progress bar: the rule under the number, and what screen readers read */
  children: ReactNode;
}

/**
 * The scratched progress counter (spec 36): the percent drawn by hand in the theme's accent, forest ink on sand in
 * light and sand chalk on forest in dark. The look is two generated SVG filters on the page's own fonts: a stretched
 * noise warps the edges, a streaked noise eats gaps into the strokes, and two outlined ghosts drawn off-register
 * double them. The number counts up through every value on its way (countStep), and the ghosts shift on each tick,
 * so it reads as counting, not as a number swapped on paper. Decorative only: the progress bar passed as children
 * and the step list carry the meaning for screen readers.
 */
export function ScratchCounter({ pct, step, steps, lang, children }: Props) {
  // the number shown counts toward the real one, a tick at a time; with reduced motion it lands at once
  const target = Math.min(100, Math.max(0, Math.round(pct) || 0));
  const [shown, setShown] = useState(target);
  const shownRef = useRef(target);
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let last = 0;
    const tick = (now: number) => {
      if (shownRef.current === target) return;
      if (reduce || now - last >= TICK_MS) {
        last = now;
        shownRef.current = reduce ? target : countStep(shownRef.current, target);
        setShown(shownRef.current);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target]);
  const { digits, sign } = counterText(shown, lang);

  // useId gives characters a CSS url() does not take
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const ink = `jk-scratch-a${id}`;
  const ghost = `jk-scratch-b${id}`;

  return (
    <div className={styles.counter}>
      <svg className={styles.counterDefs} width="0" height="0" aria-hidden="true" focusable="false">
        <ScratchFilter id={ink} seed={3} grit={11} />
        <ScratchFilter id={ghost} seed={7} grit={19} />
      </svg>
      <div aria-hidden="true">
        <span className={styles.counterEyebrow} lang={lang}>
          {stepText(step, steps, lang)}
        </span>
        <div className={styles.counterNum} lang={lang}>
          <span className={styles.counterNow} data-tick={shown % 2}>
            <span className={styles.counterGhost} data-layer="1" style={{ filter: `url(#${ghost})` }}>
              {digits}
              <span className={styles.counterSign}>{sign}</span>
            </span>
            <span className={styles.counterGhost} data-layer="2" style={{ filter: `url(#${ink})` }}>
              {digits}
              <span className={styles.counterSign}>{sign}</span>
            </span>
            <span className={styles.counterInk} style={{ filter: `url(#${ink})` }}>
              {digits}
              <span className={styles.counterSign}>{sign}</span>
            </span>
          </span>
        </div>
      </div>
      {children}
    </div>
  );
}

/** warp the edges with a noise stretched along the strokes, then streak gaps into them as chalk leaves on a wall */
function ScratchFilter({ id, seed, grit }: { id: string; seed: number; grit: number }) {
  return (
    <filter id={id} x="-8%" y="-8%" width="116%" height="116%" colorInterpolationFilters="sRGB">
      <feTurbulence type="fractalNoise" baseFrequency="0.012 0.22" numOctaves="2" seed={seed} result="warp" />
      <feDisplacementMap in="SourceGraphic" in2="warp" scale="7" xChannelSelector="R" yChannelSelector="G" result="rough" />
      <feTurbulence type="fractalNoise" baseFrequency="0.45 0.035" numOctaves="2" seed={grit} result="grit" />
      <feColorMatrix in="grit" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -2.6 0 0 0 2.05" result="holes" />
      <feComposite in="rough" in2="holes" operator="in" />
    </filter>
  );
}
