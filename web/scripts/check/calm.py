"""Spec 34.5 + 34.6 checks and shots: python scripts/check/calm.py <label> <out_dir>   (from web/)

- risk cards: the first two EPZ (rmg_epz) and MY (migrant_text) cards at 1440 and 390, light; every card's height;
  per card the tinted boxes and badge styles (34.6: at most 1 and 2).
- vote table: the Council tab's vote table at 1440 and 820 (shots); at 820/1024/1280/1440 no cell's scrollWidth
  exceeds its clientWidth and no two header labels intersect (34.5).
- print: each EPZ card's text in print media, to diff against an earlier run ("nothing lost").
Writes <out_dir>/report.json. Expects the web app on :3000 and a fake-mode backend on :8000, like shot.py.
"""
import base64
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shot  # noqa: E402
from websockets.sync.client import connect  # noqa: E402

label, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

SAMPLES = {"epz": "rmg_epz", "my": "migrant_text"}

OPEN_VIEW = """
  await until(() => document.querySelector('[class*=viewTab]'), 30000);
  (await until(() => [...document.querySelectorAll('[class*=viewTab]')].find(b => b.textContent.includes('{view}')))).click();
  await new Promise(r => setTimeout(r, 900));
  return true;"""

CARDS = r"""
  const cards = [...document.querySelectorAll('article[id^=risk-]')];
  const skip = (el) => el.closest('button, [role=img]') || el.matches('svg, svg *');
  const tinted = (card) => {
    const cbg = getComputedStyle(card).backgroundColor, cw = card.getBoundingClientRect().width;
    return [...card.querySelectorAll('*')].filter(el => {
      if (!el.offsetParent || skip(el)) return false;
      const bg = getComputedStyle(el).backgroundColor;
      return bg !== 'rgba(0, 0, 0, 0)' && bg !== cbg && el.getBoundingClientRect().width >= cw * 0.5;
    }).map(el => el.className.split(' ')[0].replace(/^.*?_/, ''));
  };
  // a badge: a small span or link with its own background or border (chips and pills); its style is the background,
  // border colour, radius and case
  const badges = (card) => {
    const cw = card.getBoundingClientRect().width, sigs = new Map();
    for (const el of card.querySelectorAll('span, a')) {
      if (!el.offsetParent || skip(el)) continue;
      const s = getComputedStyle(el), r = el.getBoundingClientRect();
      const hasBg = s.backgroundColor !== 'rgba(0, 0, 0, 0)';
      const hasBorder = ['Top', 'Left'].some(k => parseFloat(s[`border${k}Width`]) > 0 && s[`border${k}Style`] !== 'none') && parseFloat(s.borderTopLeftRadius) > 0;
      if ((!hasBg && !hasBorder) || r.width < 24 || r.height > 64) continue;
      const sig = [s.backgroundColor, hasBorder ? s.borderTopColor : '-', s.borderTopLeftRadius, s.textTransform].join(' | ');
      if (!sigs.has(sig)) sigs.set(sig, el.className.split(' ')[0].replace(/^.*?_/, '') || el.tagName);
    }
    return [...sigs.values()];
  };
  return cards.map(c => ({id: c.id, h: Math.round(c.getBoundingClientRect().height), folded: c.hasAttribute('data-folded'),
                          tinted: tinted(c), badges: badges(c)}));
"""

VOTE_CHECK = r"""
  const t = document.querySelector('[class*=voteTable]');
  if (!t) return {error: 'no vote table'};
  const rows = [...t.querySelectorAll('[class*=voteHeadRow], details > summary')];
  const over = [];
  for (const row of rows) for (const cell of row.querySelectorAll('*')) {
    if (!cell.offsetParent || cell.matches('svg, svg *, [role=img], [role=img] *, canvas, [class*=srOnly]')) continue;  // srOnly: 1 px by design
    if (cell.scrollWidth > cell.clientWidth + 1 && getComputedStyle(cell).display !== 'inline')
      over.push(`${cell.className.split(' ')[0]}: ${cell.scrollWidth}>${cell.clientWidth} "${cell.textContent.slice(0, 40)}"`);
  }
  const head = t.querySelector('[class*=voteHeadRow]');
  const labels = head && head.offsetParent ? [...head.children].map(c => c.getBoundingClientRect()).filter(r => r.width) : [];
  // the text inside each header cell: its real ink box, not the grid track
  const inks = head && head.offsetParent ? [...head.children].map(c => { const rg = document.createRange(); rg.selectNodeContents(c); return rg.getBoundingClientRect(); }) : [];
  const hits = [];
  for (let i = 0; i < inks.length; i++) for (let j = i + 1; j < inks.length; j++) {
    const a = inks[i], b = inks[j];
    if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) hits.push(`${i}x${j}`);
  }
  for (let i = 0; i + 1 < inks.length; i++) if (inks[i].right > labels[i + 1].left) hits.push(`ink ${i} runs into cell ${i + 1}`);
  return {rows: rows.length, overflow: over, header_hits: hits, header: head && head.offsetParent ? 'shown' : 'hidden',
          outcome_lines: [...t.querySelectorAll('[class*=voteOutcome]')].map(o => Math.round(o.getBoundingClientRect().height))};
"""


def clip_shot(tab, selector, path, pad=8):
    r = tab.js(f"""(() => {{ const e = document.querySelector('{selector}'); if (!e) return null; e.scrollIntoView({{block: 'center'}});
                  const b = e.getBoundingClientRect(); return {{x: b.left + scrollX, y: b.top + scrollY, w: b.width, h: b.height}}; }})()""")
    if not r:
        print("  no element", selector)
        return
    time.sleep(0.4)
    clip = {"x": max(0, r["x"] - pad), "y": max(0, r["y"] - pad), "width": r["w"] + 2 * pad, "height": r["h"] + 2 * pad, "scale": 1}
    data = tab.call("Page.captureScreenshot", format="png", clip=clip, captureBeyondViewport=True)["data"]
    path.write_bytes(base64.b64decode(data))
    print("  saved", path.name)


def main():
    proc, ws_url = shot.launch()
    report = {}
    try:
        with connect(ws_url, max_size=None, open_timeout=20) as ws:
            tab = shot.Tab(ws)
            tab.call("Page.enable")
            tab.call("Runtime.enable")
            tab.call("Page.addScriptToEvaluateOnNewDocument", source="try{localStorage.setItem('jukti-theme','light')}catch(e){}")
            shot.set_width(tab, 1440)
            tab.goto(shot.ORIGIN + "/login", 1500)
            shot.sign_in(tab)
            jobs = {k: shot.start_job(tab, s) for k, s in SAMPLES.items()}
            for k, j in jobs.items():
                print(k, j, shot.wait_job(tab, j))
            for k, j in jobs.items():
                for w in (1440, 390):
                    shot.set_width(tab, w)
                    tab.goto(f"{shot.ORIGIN}/counsel/{j}", 2500)
                    tab.js(shot.drive(OPEN_VIEW.format(view="Memo")))
                    report[f"cards-{k}-{w}"] = tab.js(shot.drive(CARDS))
                    clip_shot(tab, "article[id^=risk-]", out / f"risk-card-{k}-{w}.png")
                    clip_shot(tab, "article[id^=risk-]:nth-of-type(2)", out / f"risk-card2-{k}-{w}.png")
                    # the filter bar above the cards
                    clip_shot(tab, "[class*=memoFilters]", out / f"filters-{k}-{w}.png")
            j = jobs["my"]
            for w in (1440, 1280, 1024, 820):
                shot.set_width(tab, w)
                tab.goto(f"{shot.ORIGIN}/counsel/{j}", 2500)
                tab.js(shot.drive(OPEN_VIEW.format(view="Council")))
                report[f"votes-my-{w}"] = tab.js(shot.drive(VOTE_CHECK))
                if w in (1440, 820):
                    clip_shot(tab, "[class*=voteTable]", out / f"vote-table-my-{w}.png")
            j = jobs["epz"]
            for w in (1440, 1280, 1024, 820):
                shot.set_width(tab, w)
                tab.goto(f"{shot.ORIGIN}/counsel/{j}", 2500)
                tab.js(shot.drive(OPEN_VIEW.format(view="Council")))
                report[f"votes-epz-{w}"] = tab.js(shot.drive(VOTE_CHECK))
                if w in (1440, 820):
                    clip_shot(tab, "[class*=voteTable]", out / f"vote-table-epz-{w}.png")
            # print media still shows everything: the first EPZ card's text on screen (opened) vs in print
            shot.set_width(tab, 1440)
            tab.goto(f"{shot.ORIGIN}/counsel/{jobs['epz']}", 2500)
            tab.js(shot.drive(OPEN_VIEW.format(view="Memo")))
            tab.call("Emulation.setEmulatedMedia", media="print")
            time.sleep(0.5)
            report["print-epz-text"] = tab.js("[...document.querySelectorAll('article[id^=risk-]')].map(a => a.innerText)")
            tab.call("Emulation.setEmulatedMedia", media="")
    finally:
        proc.terminate()
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in report.items():
        if k.startswith("cards"):
            print(k, [(c["h"], len(c["tinted"]), c["tinted"], c["badges"]) for c in v[:3]], "heights:", [c["h"] for c in v])
        elif k.startswith("votes"):
            print(k, json.dumps(v)[:600])


main()
