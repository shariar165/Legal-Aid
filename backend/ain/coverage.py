"""Coverage report (spec 33 step 0.1): how much law, how many rule cells and how many samples each destination has.

One count, three readers: `python -m eval.coverage` (the before/after numbers of every quantity step),
`GET /api/coverage` (public, no job data) and /docs. Nothing here calls a model or reaches a prompt.

A rule × destination cell is:
  ok       the playbook rule has an anchor in that country's pack (`pack_anchors`);
  n/a      a true absence, sourced in corpus/coverage_gaps.yaml (e.g. Saudi Arabia has no statutory minimum wage);
  missing  neither: a section we have not cut yet.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache

import yaml

from ain import config, countries
from ain.agents.risk_analyst import Rule, load_rules
from ain.retrieval import get_corpus

GAPS_FILE = config.BACKEND / "corpus" / "coverage_gaps.yaml"
GOLD_FILE = config.BACKEND / "eval" / "gold.yaml"  # shipped to Railway by scripts/railway_up.sh
HOME = "BD"
MARK = {"ok": "✓", "n/a": "n/a", "missing": "·"}


def load_gaps() -> list[dict]:
    return yaml.safe_load(GAPS_FILE.read_text(encoding="utf-8")) or []


def country_rules(rules: list[Rule] | None = None) -> list[Rule]:
    """Rules that read a destination's own law: a registry pack in `packs` or in `pack_anchors`."""
    packs = {c.pack for c in countries.load_countries()}
    return [r for r in (rules or load_rules()) if (set(r.packs) | set(r.pack_anchors)) & packs]


@lru_cache
def doc_country(name: str) -> str:
    """The registry country a demo document is about (the detection ingestion's facts use), else Bangladesh."""
    from ain.agents.ingestion import Unreadable, extract

    try:
        text = extract((config.DEMO_DIR / "docs" / name).read_bytes(), name).text
    except (OSError, ImportError, Unreadable):  # a photo with no cached OCR on a server without EasyOCR
        return "?"
    c = countries.detect(text)
    return c.code if c else HOME


def _gold_docs() -> list[str] | None:
    if not GOLD_FILE.exists():
        return None
    return list(yaml.safe_load(GOLD_FILE.read_text(encoding="utf-8")))


def _figures(c: countries.Country) -> dict[str, str | None]:
    mw, cap, hours = c.min_wage, c.deduction_cap, c.hours_limit
    eos = c.end_of_service
    return {
        "min_wage": f"{c.currency} {mw['amount']:,}" if mw else None,
        "deduction_cap": f"{cap['pct']}%" if cap else None,
        "hours_limit": " · ".join(f"{hours[k]} h/{k}" for k in ("day", "week") if hours.get(k)) if hours else None,
        "end_of_service": "yes" if eos else None,
    }


def _domestic(c: countries.Country) -> str | None:
    d = c.domestic
    return (d.get("general_law") or "yes") if d else None


@lru_cache
def report() -> dict:
    from ain.api import SAMPLES  # api imports this module

    sections = get_corpus().sections
    registry = countries.load_countries()
    rules = country_rules()
    gaps = {(g["country"], g["rule"]): g for g in load_gaps()}
    gold = _gold_docs()
    per_pack = Counter(p for s in sections for p in s.packs)
    amended = Counter(p for s in sections if s.status != "in_force" for p in s.packs)
    sample_at = {s["id"]: doc_country(s["file"]) for s in SAMPLES}
    gold_at = {g: doc_country(g) for g in gold or []}

    destinations = []
    for c in registry:
        cells = {}
        for r in rules:
            if r.pack_anchors.get(c.pack):
                cells[r.id] = {"status": "ok", "anchors": [a["citation_id"] for a in r.pack_anchors[c.pack]]}
                if r.flag:
                    cells[r.id]["flag"] = r.flag
            elif (c.code, r.id) in gaps:
                g = gaps[(c.code, r.id)]
                cells[r.id] = {"status": "n/a", "reason": g["reason"], "source": g["source"], "checked": str(g["checked"])}
            else:
                cells[r.id] = {"status": "missing"}
        destinations.append({
            "code": c.code,
            "name": c.name,
            "pack": c.pack,
            "law": c.label,
            "sections": sum(per_pack[p] for p in countries.packs_of(c)),  # with its domestic-worker law (spec 33 step 1.2)
            "amended": amended[c.pack],
            "figures": _figures(c),
            "domestic": _domestic(c),
            "cells": cells,
            "samples": [sid for sid, at in sample_at.items() if at == c.code],
            "gold": [g for g, at in gold_at.items() if at == c.code],
            "help": bool(c.help.get("en") and c.help.get("bn")),
        })

    home = [s for s in sections if s.jurisdiction == HOME]
    acts = Counter(s.act_key for s in home)
    names = {s.act_key: s.act_en for s in home}
    dest_packs = {p for c in registry for p in countries.packs_of(c)}
    dest_sections = sum(1 for s in sections if set(s.packs) & dest_packs)
    statuses = Counter(cell["status"] for d in destinations for cell in d["cells"].values())
    return {
        "rules": [{"id": r.id, "flag": r.flag} for r in rules],
        "destinations": destinations,
        "bangladesh": {
            "sections": len(home),
            "acts": [{"act_key": k, "act": names[k], "sections": n} for k, n in sorted(acts.items(), key=lambda kv: (-kv[1], kv[0]))],
            "samples": [sid for sid, at in sample_at.items() if at == HOME],
            "gold": [g for g, at in gold_at.items() if at == HOME],
        },
        "other": dict(sorted(Counter(s.jurisdiction for s in sections
                                     if s.jurisdiction != HOME and not set(s.packs) & dest_packs).items())),
        "totals": {
            "sections": len(sections),
            "bangladesh_sections": len(home),
            "destination_sections": dest_sections,
            "other_sections": len(sections) - len(home) - dest_sections,
            "cells": len(rules) * len(registry),
            "cells_ok": statuses["ok"],
            "cells_na": statuses["n/a"],
            "cells_missing": statuses["missing"],
            "samples": len(SAMPLES),
            "gold_docs": None if gold is None else len(gold),
        },
    }


def to_markdown(rep: dict, title: str = "Coverage") -> str:
    t, dests, rules = rep["totals"], rep["destinations"], rep["rules"]
    gold = "not shipped" if t["gold_docs"] is None else t["gold_docs"]
    out = [
        f"# {title}",
        "",
        "Generated by `python -m eval.coverage` (spec 33 step 0.1). Do not edit by hand.",
        "",
        f"- **Corpus:** {t['sections']:,} sections: Bangladesh {t['bangladesh_sections']:,} · destinations "
        f"**{t['destination_sections']}** · international, EU and companies {t['other_sections']}",
        f"- **Rule × destination:** **{t['cells_ok']} of {t['cells']}** cells anchored · {t['cells_na']} n/a (sourced "
        f"absence) · {t['cells_missing']} missing",
        f"- **Samples:** {t['samples']} · **gold docs:** {gold}",
        "",
        "## Destinations",
        "",
        "| Code | Country | Pack | Sections | Amended | Min wage | Deduction cap | Hours | End-of-service | Domestic "
        "| Cells ✓ / n/a / · | Samples | Gold | Help |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for d in dests:
        f = d["figures"]
        n = Counter(c["status"] for c in d["cells"].values())
        out.append(
            f"| {d['code']} | {d['name']['en']} | `{d['pack']}` | {d['sections']} | {d['amended']} | "
            + " | ".join(f[k] or "—" for k in ("min_wage", "deduction_cap", "hours_limit", "end_of_service"))
            + f" | {d['domestic'] or '—'} | {n['ok']} / {n['n/a']} / {n['missing']} | "
            f"{', '.join(d['samples']) or '—'} | {', '.join(d['gold']) or '—'} | {'✓' if d['help'] else '—'} |"
        )
    out += [
        "",
        "## Rule × destination",
        "",
        "✓ anchored in the country's own law · n/a a sourced absence (below) · · missing. "
        "A rule behind a config flag is marked †.",
        "",
        "| Rule | " + " | ".join(d["code"] for d in dests) + " |",
        "|---|" + "---|" * len(dests),
    ]
    for r in rules:
        name = f"{r['id']}{' †' if r['flag'] else ''}"
        out.append(f"| {name} | " + " | ".join(MARK[d["cells"][r["id"]]["status"]] for d in dests) + " |")
    flagged = [f"{r['id']}: `{r['flag']}`" for r in rules if r["flag"]]
    if flagged:
        out += ["", "† in a prompt only while its flag is on: " + "; ".join(flagged) + "."]
    na = [(d["code"], rid, c) for d in dests for rid, c in d["cells"].items() if c["status"] == "n/a"]
    out += ["", "## Sourced absences (`corpus/coverage_gaps.yaml`)", ""]
    out += [f"- **{code} · {rid}:** {c['reason']} Source: {c['source']} (checked {c['checked']})" for code, rid, c in na] or ["None."]
    bd = rep["bangladesh"]
    out += [
        "",
        "## Bangladesh",
        "",
        f"{bd['sections']:,} sections. Samples: {', '.join(bd['samples']) or '—'}. Gold: {', '.join(bd['gold']) or '—'}.",
        "",
        "| Act | Key | Sections |",
        "|---|---|---|",
        *(f"| {a['act']} | `{a['act_key']}` | {a['sections']} |" for a in bd["acts"]),
        "",
        "## International, EU and companies",
        "",
        "| Jurisdiction | Sections |",
        "|---|---|",
        *(f"| {j} | {n} |" for j, n in rep["other"].items()),
        "",
    ]
    return "\n".join(out)
