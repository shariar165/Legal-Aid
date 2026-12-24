"""The Bangla sentences worth recording before anyone asks for them (spec 39): web/voice/lines.json, which
web/scripts/voice/record.mjs turns into sound. They are every fixed line a card can have, for every country, and what the
samples say on the running site. A sentence that is missing is no fault: it is made when asked for, a moment later.

    python -m scripts.voice_lines https://jukti-bd.vercel.app     (from backend/; runs each Citizen sample once, as a visitor)
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from dataclasses import replace

import httpx

from ain import config, countries
from ain.agents.drafter import PAY_PERIOD, citizen_view
from ain.agents.risk_analyst import _risk_from_rule, load_rules
from ain.models import CitizenView, L10n, PackDecision, RouteDecision

OUT = config.BACKEND.parent / "web" / "voice" / "lines.json"
NO_LETTER = L10n(bn="", en="")


def said(view: CitizenView) -> list[str]:
    """What the Listen buttons of the cards read: title, big figure, lines (web/src/lib/voice/script.ts)."""
    return [text.bn for card in view.cards for text in (card.title, card.big, *card.lines) if text]


def fixed() -> Iterator[str]:
    """Every card a rule of the playbook can put before a worker, under each law it runs for."""
    rules = [replace(rule, flag=None) for rule in load_rules()]  # the site may have features on that are off here
    laws = [{pack} for rule in rules for pack in rule.packs]
    laws += [{"bd_migration", pack} for country in countries.load_countries() for pack in countries.packs_of(country)]
    for packs in laws:
        route = RouteDecision(packs=[PackDecision(pack=p, label=p, reason="") for p in sorted(packs)])
        for period in (None, *PAY_PERIOD):
            for complete in (True, False):
                yield from said(citizen_view(route, [], [], None, NO_LETTER, [], period, complete))
        for rule in rules:
            if rule.active(packs):
                risk, _ = _risk_from_rule(rule, 1, "", [], packs)
                yield from said(citizen_view(route, [risk], [], None, NO_LETTER, []))


def samples(site: str) -> Iterator[CitizenView]:
    with httpx.Client(base_url=site, timeout=120) as visitor:
        for sample in visitor.get("/api/samples").raise_for_status().json():
            if "citizen" not in sample["surfaces"]:  # it has no Listen button, and a hidden one would spend the free quota
                continue
            print(sample["id"], flush=True)
            job = "/api/jobs/" + visitor.post("/api/analyze", data={"sample_id": sample["id"]}).raise_for_status().json()["job_id"]
            with visitor.stream("GET", f"{job}/events") as events:  # open until the run ends
                for line in events.iter_lines():
                    event = json.loads(line[5:]) if line.startswith("data:") else {}
                    if event.get("type") == "ocr_check":  # the visitor's "yes, that is my salary"
                        visitor.post(f"{job}/confirm", json={"value": event["data"]["value"]}).raise_for_status()
            yield CitizenView.model_validate(visitor.get(f"{job}/result").raise_for_status().json()["citizen"])


def main(site: str) -> None:
    views = list(samples(site))
    cards = [*fixed(), *(line for view in views for line in said(view))]
    lines = {
        "cards": sorted({line for line in cards if "{" not in line}),  # a law without a figure leaves its {blank}
        "letters": sorted({view.letter.bn for view in views}),
    }
    OUT.write_text(json.dumps(lines, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines['cards'])} card lines and {len(lines['letters'])} letters -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
