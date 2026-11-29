# UI audit: citizen-light @ e7f53fb

`python web/scripts/check/shot.py audit-all` · 2026-11-29 21:01 · llm_mode `fake` · dense retrieval `False` · Four Ledgers `?` · sample `migrant_text` · Chrome/158.0.8127.88 · http://localhost:3000

Rules: `web/scripts/check/audit_js.py`. Bytes are a first visit (cache off), since the page was opened, decoded and on the wire. axe-core: WCAG 2.0/2.1/2.2 A + AA tags. "Running" is the photo sample paused at its salary check. Δ is the change from `citizen-light-before`.

| state | width | theme | axe | Δ | axe nodes | targets <24 | Δ | <44 (phone) | inline links <24 | text <14 | Δ | Latin <14 | Δ | Bangla <16 | Δ | Bangla <14 | sideways | height | Δ | fonts KB | Δ | fonts KB wire | CSS KB | Δ | CSS KB wire |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Citizen · home | 390 | light | 0 |  | 0 | 2 |  | 3 | 0 | 0 |  | 0 |  | 0 |  | 0 |  | 900 |  | 183 | -284 | 187 | 64 | -1 | 14 |
| Citizen · result (bn) | 390 | light | 0 |  | 0 | 0 |  | 0 | 0 | 0 |  | 0 |  | 8 |  | 0 |  | 2,702 |  | 448 |  | 452 | 144 |  | 28 |
| Counsel · Memo | 390 | light | 0 |  | 0 | 2 |  | 40 | 0 | 129 |  | 85 |  | 4 |  | 1 |  | 6,158 |  | 448 |  | 452 | 144 |  | 28 |

## axe violations

None.

## Examples (widest light run of each state)

### Citizen · home · 390
Reached: আপনার চুক্তিপত্র কি নিরাপদ?
- Latin sizes: 14px×1, 16px×2
- Bangla sizes: 16px×18, 20px×3, 28px×2
- small target: input.visuallyHidden 1×1 ""
- small target: input.visuallyHidden 1×1 ""
- CSS: 1pqcrjiajxf8s.css (46 KB), 1ohc2yfwj6799.css (12 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 7 files: 47, 39, 39, 35, 8, 8, 8 KB

### Citizen · result (bn) · 390
Reached: কাগজের বেতন থেকে মাসে RM 650 কেটে নেওয়া হবে
- Latin sizes: 14px×3, 20px×2, 28px×1
- Bangla sizes: 14px×8, 16px×26, 20px×16, 28px×3
- small text: bn 14px span.eyebrow "মালয়েশিয়া"
- small text: bn 14px span.chip "বড় বিপদ"
- small text: bn 14px span "চুক্তিতে লেখা"
- small text: bn 14px span "কাগজ অনুযায়ী, বেতন-স্লিপ নয়"
- small text: bn 14px span.minTag "আইন · ন্যূনতম"
- CSS: 1mpcybsu836sx.css (81 KB), 1pqcrjiajxf8s.css (46 KB), 1ohc2yfwj6799.css (12 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 10 files: 187, 50, 47, 39, 39, 35, 27, 8, 8, 8 KB

### Counsel · Memo · 390
Reached: Memo9
- Latin sizes: 12px×85, 14px×86, 16px×10, 20px×8, 28px×1
- Bangla sizes: 12px×1, 14px×3, 16px×1
- small text: en 12px span.showSm "Demo"
- small text: en 12px span.avatar "D"
- small text: en 12px p.kicker "Legal risk memo · Prepared for"
- small text: en 12px p.kicker "Migrant worker and caseworker"
- small text: en 12px span.sev "Critical"
- small target: summary 324×22 "Laws applied: 6 sets of law · 0 not appl"
- small target: summary 156×22 "Limits of this memo"
- CSS: 1mpcybsu836sx.css (81 KB), 1pqcrjiajxf8s.css (46 KB), 1ohc2yfwj6799.css (12 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 10 files: 187, 50, 47, 39, 39, 35, 27, 8, 8, 8 KB

