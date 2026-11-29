# UI audit: proof-first @ 60aedd9

`python web/scripts/check/shot.py audit-all` · 2026-11-29 20:15 · llm_mode `fake` · dense retrieval `False` · Four Ledgers `?` · sample `migrant_text` · Chrome/158.0.8127.88 · http://localhost:3000

Rules: `web/scripts/check/audit_js.py`. Bytes are a first visit (cache off), since the page was opened, decoded and on the wire. axe-core: WCAG 2.0/2.1/2.2 A + AA tags. "Running" is the photo sample paused at its salary check. Δ is the change from `counsel-type-390`.

| state | width | theme | axe | Δ | axe nodes | targets <24 | Δ | <44 (phone) | inline links <24 | text <14 | Δ | Latin <14 | Δ | Bangla <16 | Δ | Bangla <14 | sideways | height | Δ | fonts KB | Δ | fonts KB wire | CSS KB | Δ | CSS KB wire |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Counsel · start | 390 | light | 0 |  | 0 | 0 |  | 4 | 0 | 14 |  | 11 |  | 6 |  | 0 |  | 3,183 | +103 | 467 |  | 472 | 139 |  | 27 |
| Counsel · Memo | 390 | light | 0 |  | 0 | 1 |  | 31 | 0 | 135 |  | 98 |  | 10 |  | 1 |  | 9,133 | +47 | 495 |  | 500 | 139 |  | 27 |
| Counsel · Checks | 390 | light | 0 |  | 0 | 1 |  | 30 | 0 | 129 |  | 109 |  | 8 |  | 0 |  | 13,939 |  | 495 |  | 500 | 139 |  | 27 |
| Counsel · start | 390 | dark | 0 |  | 0 | 0 |  | 4 | 0 | 14 |  | 11 |  | 6 |  | 0 |  | 3,183 | +103 | 467 |  | 472 | 139 |  | 27 |
| Counsel · Memo | 390 | dark | 0 |  | 0 | 1 |  | 31 | 0 | 135 |  | 98 |  | 10 |  | 1 |  | 9,133 | +47 | 495 |  | 500 | 139 |  | 27 |
| Counsel · Checks | 390 | dark | 0 |  | 0 | 1 |  | 30 | 0 | 129 |  | 109 |  | 8 |  | 0 |  | 13,939 |  | 495 |  | 500 | 139 |  | 27 |

## axe violations

None.

## Examples (widest light run of each state)

### Counsel · start · 390
Reached: Review a contract for legal risk, with every citation verified.
- Latin sizes: 12px×11, 14px×31, 16px×4, 20px×7, 32px×1
- Bangla sizes: 14px×6, 16px×1
- small text: en 12px span.chip "Offline demo"
- small text: en 12px span.avatar "D"
- small text: en 12px p.kicker "Counsel mode · Bangladesh & migrant labo"
- small text: en 12px h2#samples-title "Or try a sample contract"
- small text: en 12px span.sampleKind "Phone photo"
- CSS: 0z4y_l0-qhz69.css (76 KB), 1pepvkdgyh572.css (45 KB), 25g_1sup70ux9.css (13 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 11 files: 187, 50, 47, 39, 39, 39, 35, 8, 8, 8, 8 KB

### Counsel · Memo · 390
Reached: Memo9
- Latin sizes: 12px×98, 14px×58, 16px×10, 20px×14, 28px×1
- Bangla sizes: 12px×1, 14px×9, 16px×1
- small text: en 12px span.showSm "Demo"
- small text: en 12px span.avatar "D"
- small text: en 12px p.kicker "Legal risk memo · Prepared for"
- small text: en 12px p.kicker "Migrant worker and caseworker"
- small text: en 12px span.sev "Critical"
- small target: summary 156×22 "Limits of this memo"
- CSS: 0z4y_l0-qhz69.css (76 KB), 1pepvkdgyh572.css (45 KB), 25g_1sup70ux9.css (13 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 12 files: 187, 50, 47, 39, 39, 39, 35, 27, 8, 8, 8, 8 KB

### Counsel · Checks · 390
Reached: Checks27/28
- Latin sizes: 12px×109, 14px×236, 16px×1, 26px×1, 28px×1
- Bangla sizes: 14px×8
- small text: en 12px span.showSm "Demo"
- small text: en 12px span.avatar "D"
- small text: en 12px span.statLabel "legal claims checked"
- small text: en 12px span.statLabel "passed every check"
- small text: en 12px span.statLabel "passed with a warning"
- small target: a.citeLink 162×22 "Contract Act 1872 · s.28"
- CSS: 0z4y_l0-qhz69.css (76 KB), 1pepvkdgyh572.css (45 KB), 25g_1sup70ux9.css (13 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 12 files: 187, 50, 47, 39, 39, 39, 35, 27, 8, 8, 8, 8 KB

