# UI audit: memo-scan @ 20cabf0

`python web/scripts/check/shot.py audit-all` · 2026-11-29 20:34 · llm_mode `fake` · dense retrieval `False` · Four Ledgers `?` · sample `migrant_text` · Chrome/158.0.8127.88 · http://localhost:3000

Rules: `web/scripts/check/audit_js.py`. Bytes are a first visit (cache off), since the page was opened, decoded and on the wire. axe-core: WCAG 2.0/2.1/2.2 A + AA tags. "Running" is the photo sample paused at its salary check. Δ is the change from `counsel-type-820`.

| state | width | theme | axe | Δ | axe nodes | targets <24 | Δ | <44 (phone) | inline links <24 | text <14 | Δ | Latin <14 | Δ | Bangla <16 | Δ | Bangla <14 | sideways | height | Δ | fonts KB | Δ | fonts KB wire | CSS KB | Δ | CSS KB wire |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Counsel · Case Desk (en) | 820 | light | 0 |  | 0 | 1 |  |  | 0 | 82 |  | 77 |  | 3 |  | 0 |  | 3,204 |  | 495 |  | 500 | 142 | +3 | 27 |
| Counsel · Memo | 820 | light | 0 |  | 0 | 2 | +1 |  | 0 | 131 | -6 | 85 | -13 | 4 | -6 | 1 |  | 4,401 | -1,541 | 495 |  | 500 | 142 | +3 | 27 |
| Counsel · Case Desk (en) | 820 | dark | 0 |  | 0 | 1 |  |  | 0 | 82 |  | 77 |  | 3 |  | 0 |  | 3,204 |  | 495 |  | 500 | 142 | +3 | 27 |
| Counsel · Memo | 820 | dark | 0 |  | 0 | 2 | +1 |  | 0 | 131 | -6 | 85 | -13 | 4 | -6 | 1 |  | 4,401 | -1,541 | 495 |  | 500 | 142 | +3 | 27 |

## axe violations

None.

## Examples (widest light run of each state)

### Counsel · Case Desk (en) · 820
Reached: Case Desk
- Latin sizes: 12px×77, 14px×30, 16px×13, 28px×4, 40px×2
- Bangla sizes: 14px×3, 16px×1
- small text: en 12px span.showSm "Demo"
- small text: en 12px span.avatar "D"
- small text: bn 14px button "বাংলা"
- small text: en 12px span "written in the contract"
- small text: en 12px span "on paper, not a payslip"
- small target: a 316×18 "Overseas Employment and Migrants Act 201"
- CSS: 1_g9ntdcp6qvj.css (79 KB), 342w7zl_fvfsq.css (45 KB), 25g_1sup70ux9.css (13 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 12 files: 187, 50, 47, 39, 39, 39, 35, 27, 8, 8, 8, 8 KB

### Counsel · Memo · 820
Reached: Memo9
- Latin sizes: 12px×85, 14px×86, 16px×11, 20px×8, 28px×1
- Bangla sizes: 12px×1, 14px×3, 16px×2
- small text: en 12px span.showSm "Demo"
- small text: en 12px span.avatar "D"
- small text: en 12px p.kicker "Legal risk memo · Prepared for"
- small text: en 12px p.kicker "Migrant worker and caseworker"
- small text: en 12px span.sev "Critical"
- small target: summary 722×22 "Laws applied: 6 sets of law · 0 not appl"
- small target: summary 156×22 "Limits of this memo"
- CSS: 1_g9ntdcp6qvj.css (79 KB), 342w7zl_fvfsq.css (45 KB), 25g_1sup70ux9.css (13 KB), 0kfz0zyaojuy2.css (5 KB)
- fonts: 12 files: 187, 50, 47, 39, 39, 39, 35, 27, 8, 8, 8, 8 KB

