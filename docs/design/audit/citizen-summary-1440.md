# UI audit: citizen-summary @ a365510

`python web/scripts/check/shot.py audit-all` · 2026-11-29 20:57 · llm_mode `fake` · dense retrieval `False` · Four Ledgers `?` · sample `migrant_text` · Chrome/158.0.8127.88 · http://localhost:3000

Rules: `web/scripts/check/audit_js.py`. Bytes are a first visit (cache off), since the page was opened, decoded and on the wire. axe-core: WCAG 2.0/2.1/2.2 A + AA tags. "Running" is the photo sample paused at its salary check. Δ is the change from `citizen-progress`.

| state | width | theme | axe | Δ | axe nodes | targets <24 | Δ | <44 (phone) | inline links <24 | text <14 | Δ | Latin <14 | Δ | Bangla <16 | Δ | Bangla <14 | sideways | height | Δ | fonts KB | Δ | fonts KB wire | CSS KB | Δ | CSS KB wire |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Citizen · result (bn) | 1440 | light | 0 |  | 0 | 0 |  |  | 0 | 0 |  | 0 |  | 8 |  | 0 |  | 2,679 | -306 | 495 |  | 500 | 145 | +7 | 28 |
| Citizen · result (en) | 1440 | light | 0 |  | 0 | 0 |  |  | 0 | 4 |  | 4 |  | 1 |  | 0 |  | 2,735 |  | 495 |  | 500 | 145 |  | 28 |
| Citizen · result (bn) | 1440 | dark | 0 |  | 0 | 0 |  |  | 0 | 0 |  | 0 |  | 8 |  | 0 |  | 2,679 | -306 | 495 |  | 500 | 145 | +7 | 28 |
| Citizen · result (en) | 1440 | dark | 0 |  | 0 | 0 |  |  | 0 | 4 |  | 4 |  | 1 |  | 0 |  | 2,735 |  | 495 |  | 500 | 145 |  | 28 |

## axe violations

None.

## Examples (widest light run of each state)

### Citizen · result (bn) · 1440
Reached: কাগজের বেতন থেকে মাসে RM 650 কেটে নেওয়া হবে
- Latin sizes: 14px×3, 20px×2, 28px×1
- Bangla sizes: 14px×8, 16px×26, 20px×16, 28px×3
- small text: bn 14px span.eyebrow "মালয়েশিয়া"
- small text: bn 14px span.chip "বড় বিপদ"
- small text: bn 14px span "চুক্তিতে লেখা"
- small text: bn 14px span "কাগজ অনুযায়ী, বেতন-স্লিপ নয়"
- small text: bn 14px span.minTag "আইন · ন্যূনতম"
- CSS: 1mpcybsu836sx.css (81 KB), 1pqcrjiajxf8s.css (46 KB), 25g_1sup70ux9.css (13 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 12 files: 187, 50, 47, 39, 39, 39, 35, 27, 8, 8, 8, 8 KB

### Citizen · result (en) · 1440
Reached: RM 650 a month is taken from the salary on paper
- Latin sizes: 12px×4, 14px×5, 16px×25, 20px×14, 28px×3
- Bangla sizes: 14px×1, 16px×1
- small text: en 12px span "written in the contract"
- small text: en 12px span "on paper, not a payslip"
- small text: en 12px span.minTag "Law · minimum"
- small text: en 12px span.minTag "RM 1,700"
- small text: bn 14px p.resultFoot "Decision support, not legal advice · সিদ"
- CSS: 1mpcybsu836sx.css (81 KB), 1pqcrjiajxf8s.css (46 KB), 25g_1sup70ux9.css (13 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 12 files: 187, 50, 47, 39, 39, 39, 35, 27, 8, 8, 8, 8 KB

