"use client";

import { useId, useState, type ReactNode } from "react";
import { counterText, stepText } from "@/lib/citizen/counter";
import type { Lang } from "@/lib/citizen/i18n";
import styles from "./citizen.module.css";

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
 * double them. Each new number cuts in (scratchIn); the one before lingers as a faint ghost. Decorative only: the
 * progress bar passed as children and the step list carry the meaning for screen readers.
 */
export function ScratchCounter({ pct, step, steps, lang, children }: Props) {
  const { digits, sign } = counterText(pct, lang);
  // the number before this one, kept for one fade (state adjusted during render, as React's docs describe)
  const [shown, setShown] = useState(digits);
  const [prev, setPrev] = useState<string | null>(null);
  if (digits !== shown) {
    setPrev(shown);
    setShown(digits);
  }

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
          {prev !== null && (
            <span key={`prev-${prev}`} className={styles.counterPrev} style={{ filter: `url(#${ghost})` }}>
              {prev}
              <span className={styles.counterSign}>{sign}</span>
            </span>
          )}
          <span key={digits} className={styles.counterNow}>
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
