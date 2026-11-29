"""Who is bound by an international instrument: Bangladesh and the destination country (spec 29 step 2.1).

`corpus/ratifications.yaml` is a fact table, not statute text: one row per international instrument in the corpus
(ILO conventions and protocol, the UN Migrant Workers Convention) and per country (Bangladesh and every destination in
countries.yaml), checked against NORMLEX or the UN Treaty Collection. An instrument binds a state only once it has
ratified it and it is in force for that state; a claim resting on one that binds neither party is an international
standard, persuasive but not binding. The note is added to Gate 1's detail and shown as a badge; no gate decision changes.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from functools import cache

import yaml

from ain import config, countries
from ain.models import L10n, PartyRatification, Ratification

TABLE_FILE = config.BACKEND / "corpus" / "ratifications.yaml"
BD = "BD"
BD_NAME = L10n(en="Bangladesh", bn="বাংলাদেশ")
# ILO-C181 -> C181, ILO-P029 -> P029, UN-ICRMW-1990 -> ICRMW; supervisory comments (ILO-CEACR-…) are not instruments
INSTRUMENT = re.compile(r"^(?:ILO-([CP]\d{3})|UN-([A-Z]+)-\d{4})$")


@cache
def table() -> dict[str, dict]:
    return yaml.safe_load(TABLE_FILE.read_text(encoding="utf-8"))["instruments"]


def instrument(act_key: str) -> str | None:
    m = INSTRUMENT.match(act_key)
    return (m.group(1) or m.group(2)) if m else None


def parties(destination_code: str | None) -> list[str]:
    """The states whose ratification matters for a document: Bangladesh, and the country where the job is."""
    return [BD] + ([destination_code] if destination_code and destination_code != BD else [])


def _name(code: str) -> L10n:
    if code == BD:
        return BD_NAME
    c = next(c for c in countries.load_countries() if c.code == code)
    return L10n(en=c.name["en"], bn=c.name["bn"])


def _join(names: list[str], word: str) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def _note(yes: list[L10n], no: list[L10n], pending: list[PartyRatification] = ()) -> L10n:
    later = L10n(en="".join(f" {p.name.en} ratified it on {p.date}; it is binding there only from {p.in_force}." for p in pending),
                 bn="".join(f" {p.name.bn} {p.date} তারিখে অনুসমর্থন করেছে; {p.in_force} থেকে বাধ্যতামূলক।" for p in pending))
    if not no and not yes:
        return L10n(en=f"Not binding here yet: an international standard (persuasive).{later.en}",
                    bn=f"এখনো এখানে বাধ্যতামূলক নয়: আন্তর্জাতিক মানদণ্ড।{later.bn}")
    if not no:
        return L10n(en=f"Ratified by {_join([n.en for n in yes], 'and')}.{later.en}",
                    bn=f"{_join([n.bn for n in yes], 'ও')} অনুসমর্থন করেছে।{later.bn}")
    if not yes:
        return L10n(en=f"Not ratified by {_join([n.en for n in no], 'or')}: an international standard (persuasive), not binding law here.{later.en}",
                    bn=f"{_join([n.bn for n in no], 'বা')} অনুসমর্থন করেনি: এটি আন্তর্জাতিক মানদণ্ড, এখানে বাধ্যতামূলক আইন নয়।{later.bn}")
    return L10n(en=f"Ratified by {_join([n.en for n in yes], 'and')}; not by {_join([n.en for n in no], 'or')}.{later.en}",
                bn=f"{_join([n.bn for n in yes], 'ও')} অনুসমর্থন করেছে; {_join([n.bn for n in no], 'বা')} করেনি।{later.bn}")


def _bound(row: dict, today: date) -> bool:
    """Ratified, and in force for that country by `today`."""
    return bool(row["ratified"]) and not (row.get("in_force") and datetime.strptime(row["in_force"], "%d %b %Y").date() > today)


def status(act_key: str, codes: list[str], today: date | None = None) -> Ratification | None:
    """Who has ratified the instrument behind `act_key`; None for national law or a country not in the table."""
    inst = instrument(act_key)
    rows = table().get(inst) if inst else None
    if not rows or any(c not in rows["countries"] for c in codes):
        return None
    today = today or date.today()
    ps = [PartyRatification(country=c, name=_name(c), ratified=_bound(row, today), date=row.get("date"),
                            in_force=row.get("in_force") if row["ratified"] and not _bound(row, today) else None)
          for c in codes for row in [rows["countries"][c]]]
    return Ratification(instrument=inst, title=rows["title"], url=rows["url"], parties=ps,
                        persuasive=not any(p.ratified for p in ps),
                        note=_note([p.name for p in ps if p.ratified], [p.name for p in ps if not p.ratified and not p.in_force],
                                  [p for p in ps if p.in_force]))
