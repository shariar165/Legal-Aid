# Spec 36: Scratched progress counter on the analyzing screen

Approved in plan mode on 2026-12-16.

Saved on approval as `docs/specs/2026-12-16-36-scratched-counter.md`, plus a row in `docs/specs/README.md`.
Branch `claude/optimistic-cray-07v4ed`.

## Context
While a contract is analysed, the citizen sees a title, a thin 10 px progress bar (`.track`) and the four steps
(`AnalyzingScreen.tsx`). The user shared a reference video of anime episode cards: a big hand-scratched number, a thin
rule and a title under it, and a jittery cut from one number to the next. They want that *feel* for Jukti's loading
screen, **in Jukti's own colours and theme**, not a dark screen made just for this.

What we take from the video: scratched, doubled strokes; faint grain; numbers that jump with a quick cut. What we do
not take: its glyphs, artwork, Japanese titles or the dark horror look. The digits are our own fonts with a generated
SVG filter on them.

Decisions (from you): the number shows **real percent** (`pct`, which already exists, so nothing is faked), and it sits on
the **sand card**: forest ink scratched on paper in light mode, sand chalk on forest in dark mode.

## Colour analysis (what already exists, all reused)
| Role | Light | Dark | Token |
|---|---|---|---|
| Card surface | `#fcfaf5` sand paper | `#15221a` forest | `--card`, border `--line` |
| Scratched number | `#1f3d2b` forest ink | `#e8dcc4` sand chalk | `--accent` (the pair `accent`/`card` is already in `contrast.py`) |
| Eyebrow "ধাপ ২ / ৪" | `#5a6357` | `#a49e8c` | `--muted` |
| Ghost strokes | `--accent` at 45% / 25% opacity | same | decorative |
| Progress rule | fill `--accent` on `--line-strong` | same | the existing `.track` / `.trackFill` |
| Grain | **new** forest-tinted noise | existing white `--grain` | **new token `--grain-card`** |

`--accent` flips forest↔sand by itself in `:root[data-theme="dark"]`, so a single CSS rule serves both themes. The one gap
is grain: `--grain` is white noise at 9% opacity, invisible on sand paper. Add `--grain-card` in `globals.css`: a copy
of the `--grain` data-URI with a forest colour matrix (≈6% alpha) in light, and `var(--grain)` in dark.

The type scale stops at `--fs-40`, and the rule is "the only font sizes", so add **`--fs-display: clamp(88px, 28vw, 128px)`**
to `globals.css`.

## Layout (390 px, Bangla)
```
আপনার চুক্তি পড়া হচ্ছে…          ← h1, unchanged
বিনা খরচের মডেলে কয়েক মিনিট…       ← eta, unchanged
┌──────────────────────────────┐
│ ধাপ ২ / ৪                     │  eyebrow, --muted
│      ৩৮%                      │  scratched number, --fs-display, small "%"
│ ▓▓▓▓▓▓▓░░░░░░░░░░░░░░░        │  the existing .track becomes the rule under the number
└──────────────────────────────┘
 ✓ ছবি পড়া হয়েছে                  ← steps list, unchanged
 ● নাম ও পাসপোর্ট নম্বর গোপন…
```
The rule under the number *is* the progress bar: `.track` moves into the card and keeps `role="progressbar"` and
`aria-valuenow`. That adds no duplicate bar and costs about 150 px of height, not 200.

## Approach
1. **Pure function** `web/src/lib/citizen/counter.ts`, with no imports so node's test runner can load it:
   `counterText(pct, lang) → { digits, sign }`. It clamps to 0–100, rounds, and uses Bangla digits through
   `Intl.NumberFormat("bn-BD")`, the same as `formatNumber` in `lib/citizen/i18n.ts`, which it mirrors without importing
   that module's `@/` graph. Also `stepText(i, n, lang)` for the eyebrow.
2. **Component** `web/src/components/citizen/ScratchCounter.tsx`: props `pct`, `step`, `steps`, `lang`, `children`
   (the track).
   - An inline, zero-size `<svg aria-hidden>` holds two filters, with ids from `useId()`:
     `feTurbulence` (fractalNoise, `baseFrequency="0.02 0.35"`, which stretches the noise vertically) →
     `feDisplacementMap` (scale ≈ 6) for wobbly hand-drawn edges → a second high-frequency `feTurbulence` turned into an
     alpha mask with `feColorMatrix` and `feComposite operator="in"`, which leaves chalky gaps in the strokes. Filter B
     is the same with another `seed`.
   - The number is drawn three times, stacked: the main layer (filter A), ghost 1 offset (2px, −1px) at 45% opacity
     (filter B), and ghost 2 offset (−1px, 2px) at 25%. That gives the doubled, scratched strokes.
   - Font: `var(--serif)` (Source Serif 4 / Noto Serif Bengali, both already loaded; no new font), light weight,
     `transform: scaleY(1.12)` for the tall, narrow digits.
   - `key={digits}` on the layer group, so each change of the number re-mounts it and plays **scratch-in**: 360 ms,
     `steps(4)`, `clip-path: inset(0 0 100% 0)` → `inset(0)` with a 1 px jitter. The previous number stays one beat as an
     8% ghost and fades out, like the overlap between numbers in the video.
   - Idle: the ghost layers flicker in opacity every 2.4 s. Only opacity and transform are animated, never the filter,
     so the filtered text is drawn once per number.
   - The whole counter is `aria-hidden`. The progressbar inside it and the steps list (`aria-live`) already tell screen
     readers everything.
3. **`AnalyzingScreen.tsx`**: replace the bare `.track` div with `<ScratchCounter pct={pct} step={stepIndex}
   steps={STEPS.length} lang={lang}>{track}</ScratchCounter>`. The `pct` and `stepIndex` logic stays as it is (including
   the device-OCR fraction). When the run is done it shows ১০০%. The error screen does not change.
4. **CSS** in `citizen.module.css`, in a new "Analyzing: scratched counter" section next to `.track`: `.counter` (card,
   `--card` + `--grain-card`, `--line` border, `--r-lg`), `.counterEyebrow`, `.counterNum`, `.counterLayer`,
   `.counterSign` (about 0.35em), `@keyframes scratchIn` and `ghostFlicker`. In
   `@media (prefers-reduced-motion: reduce)` there is no animation: the number changes in place, with ghosts at a fixed opacity.
   If a browser has no SVG filter support, the main layer falls back to plain text.
5. **Tokens** in `globals.css`: `--fs-display`, and `--grain-card` (light and dark).

Out of scope: Counsel's Case Room and the council deliberation scene. They keep their own loading.

## Files
- new `web/src/lib/citizen/counter.ts`, `web/src/components/citizen/ScratchCounter.tsx`, `web/scripts/check/counter.test.mjs`
- `web/src/components/citizen/AnalyzingScreen.tsx`, `web/src/components/citizen/citizen.module.css`
- `web/src/app/globals.css` (2 tokens)
- `web/package.json`: `npm test` also runs `counter.test.mjs`
- `web/scripts/check/shot.py`: a `--reduced-motion` flag (CDP `Emulation.setEmulatedMedia`) if it doesn't already have one
- `docs/specs/2026-12-16-36-scratched-counter.md` + README row

## Verification
- **Gate 1:** `cd backend && python -m pytest -q` (frontend-only change, but it must pass before every commit).
  `cd web && npm run lint && npm run build && npm test`. The new test covers clamping (−5→0, 140→100), rounding,
  Bangla digits (৩৮), English digits, and the step text "ধাপ ২ / ৪" / "Step 2 of 4".
- **Gate 2:** not needed (no prompt, routing or bench change).
- **Gate 3:** with the backend in fake mode and `AIN_FAKE_PACE=0.35`, run `python scripts/check/shot.py snap` on the
  citizen-analyzing state at 390 px, in light and dark, Bangla and English, and once with reduced motion. Compare against
  the reference frames. Then `python scripts/check/shot.py audit-all --against baseline --only citizen-analyzing`: axe
  clean, text sizes OK, no new font bytes, and the counter adds under 2 KB. Run `python scripts/check/contrast.py`, which
  already covers `accent`/`card`.
- Look at the counter on a phone-sized screen: the steps list must still be visible without scrolling at 390×844.

## Outcome (2026-12-16)
Built as planned, with these changes found while building:
- **Font: the page's own sans, not the serif.** `/` does not preload the serif faces (spec 29 step 6.2), so the serif
  would have fetched a Bengali serif on every analysis. The counter uses the faces Citizen already loads: Hind Siliguri
  first for Bangla digits (`.counterNum:lang(bn)`), Inter for Latin, weight 600. The audit shows fonts unchanged (183 KB).
- **Fixed number height (1.05em).** At a display size the line box depends on whose metrics win (Inter's strut, Hind's
  digits, the small `%`), and grew to 164 px. The number gets a fixed height and its glyphs overflow it evenly; the
  layers are lifted 0.1em because Hind's digits sit low. The `%` is a flex item of its own. Card: 209 px at 390 px.
- **Filter values after a look in the browser:** warp `baseFrequency="0.012 0.22"`, scale 7; grit
  `baseFrequency="0.45 0.035"`, alpha `-2.6·R + 2.05` (the first try, `-3.2·R + 2.25`, read as a barcode). Ghosts at
  (6px, −4px) 45% and (−4px, 5px) 30%.
- **The eyebrow is 16 px in Bangla** (`.counterEyebrow:lang(bn)`), after the first audit flagged it at 14 px.
- `shot.py` needed no `--reduced-motion` flag: reduced motion was checked with Playwright's `reducedMotion: "reduce"`
  (no animation on the number or ghosts, no lingering previous number; the progressbar still reports the value).

Verified: `pytest` 528 passed; `npm run lint`, `npm run build`, `npm test` (11, 3 new) pass; `contrast.py` all pass;
Gate 3 `audit-all --only citizen-analyzing --widths 390 --themes light,dark --against baseline --out scratched-counter`:
axe 0, no Bangla text under 16 px, fonts and CSS bytes unchanged from baseline (`docs/design/audit/scratched-counter.md`).

## Revision: it should read as counting (2026-12-16, from your review of the first clip)
You saw a number replaced on paper, not processing time. Two changes:
- **Count-up.** The counter no longer swaps to the new value (with the old one fading). It counts through every value on
  the way, a tick every 40 ms (`countStep`: strides of gap/12, then single steps as it lands), and the ghost strokes
  jump between two registers on each tick. Reduced motion lands on the value at once.
- **Creep inside a running step.** A live step can take minutes, and a still number reads as paper again. Inside the
  running step the progress goes from 10% towards 90% of that step's share (`stepFraction`, time constant 30 s) and only
  the server's `step` event takes it past. The progressbar reports the same value. Before, a running step sat at 50%.

Verified: `npm test` 13 pass (2 new), lint, build, `pytest` 528 pass; Gate 3 audit of the analyzing state at 390 px:
axe 0 in light and dark. A slow fake run (`AIN_FAKE_PACE=1.0`) counts through 59 values from ৮% to ১০০%.
