# UI audit: sample-gallery @ 1d343d9

`python web/scripts/check/shot.py audit-all` · 2026-12-05 13:54 · llm_mode `fake` · dense retrieval `False` · Four Ledgers `?` · sample `migrant_text` · Chrome/158.0.8127.108 · http://localhost:3000

Rules: `web/scripts/check/audit_js.py`. Bytes are a first visit (cache off), since the page was opened, decoded and on the wire. axe-core: WCAG 2.0/2.1/2.2 A + AA tags. "Running" is the photo sample paused at its salary check.

| state | width | theme | axe | axe nodes | targets <24 | <44 (phone) | inline links <24 | text <14 | Latin <14 | Bangla <16 | Bangla <14 | sideways | height | fonts KB | fonts KB wire | CSS KB | CSS KB wire |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Citizen · home | 390 | light | 0 | 0 | 2 | 3 | 0 | 0 | 0 | 0 | 0 |  | 900 | 183 | 187 | 146 | 28 |
| Counsel · start | 390 | light | 0 | 0 | 0 | 4 | 0 | 14 | 11 | 6 | 0 |  | 3,183 | 233 | 237 | 146 | 28 |
| Citizen · home | 820 | light | 0 | 0 | 2 |  | 0 | 0 | 0 | 0 | 0 |  | 900 | 183 | 187 | 146 | 28 |
| Counsel · start | 820 | light | 0 | 0 | 0 |  | 0 | 14 | 11 | 6 | 0 |  | 1,993 | 233 | 237 | 146 | 28 |
| Citizen · home | 1440 | light | 0 | 0 | 2 |  | 0 | 0 | 0 | 0 | 0 |  | 900 | 183 | 187 | 146 | 28 |
| Counsel · start | 1440 | light | 0 | 0 | 0 |  | 0 | 14 | 11 | 6 | 0 |  | 1,744 | 233 | 237 | 146 | 28 |
| Citizen · home | 390 | dark | 0 | 0 | 2 | 3 | 0 | 0 | 0 | 0 | 0 |  | 900 | 183 | 187 | 146 | 28 |
| Counsel · start | 390 | dark | 0 | 0 | 0 | 4 | 0 | 14 | 11 | 6 | 0 |  | 3,183 | 233 | 237 | 146 | 28 |
| Citizen · home | 820 | dark | 0 | 0 | 2 |  | 0 | 0 | 0 | 0 | 0 |  | 900 | 183 | 187 | 146 | 28 |
| Counsel · start | 820 | dark | 0 | 0 | 0 |  | 0 | 14 | 11 | 6 | 0 |  | 1,993 | 233 | 237 | 146 | 28 |
| Citizen · home | 1440 | dark | 0 | 0 | 2 |  | 0 | 0 | 0 | 0 | 0 |  | 900 | 183 | 187 | 146 | 28 |
| Counsel · start | 1440 | dark | 0 | 0 | 0 |  | 0 | 14 | 11 | 6 | 0 |  | 1,744 | 233 | 237 | 146 | 28 |

## axe violations

None.

## Examples (widest light run of each state)

### Citizen · home · 1440
Reached: আপনার চুক্তিপত্র কি নিরাপদ?
- Latin sizes: 14px×1, 16px×2
- Bangla sizes: 16px×18, 20px×3, 28px×2
- small target: input.visuallyHidden 1×1 ""
- small target: input.visuallyHidden 1×1 ""
- CSS: 23rut2esohvod.css (82 KB), 3-rm2x69rxf_p.css (47 KB), 1ohc2yfwj6799.css (12 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 7 files: 47, 39, 39, 35, 8, 8, 8 KB

### Counsel · start · 1440
Reached: Review a contract for legal risk, with every citation verified.
- Latin sizes: 12px×11, 14px×32, 16px×5, 20px×7, 52px×1
- Bangla sizes: 14px×6, 16px×1
- small text: en 12px span.chip "Offline demo"
- small text: en 12px span.avatar "D"
- small text: en 12px p.kicker "Counsel mode · Bangladesh & migrant labo"
- small text: en 12px h2#samples-title "Or try a sample contract"
- small text: en 12px span.sampleKind "Phone photo"
- CSS: 23rut2esohvod.css (82 KB), 3-rm2x69rxf_p.css (47 KB), 1ohc2yfwj6799.css (12 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 8 files: 50, 47, 39, 39, 35, 8, 8, 8 KB

