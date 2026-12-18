"""Law-change alerts (spec 32): tell the owner of a saved analysis that a section it relies on has changed since the
check, and let Counsel re-run only the touched claims through the 4 gates.

- `index(result)` runs on every save: one (citation_id, hash) row per cited section, hashed from the snapshot the
  ledger keeps, so the index always describes the text the gates saw.
- `scan(corpus)` runs at startup (and by hand): a hash that differs from today's corpus, or a section that is gone,
  writes a `corpus` change.
- `mark_upstream(ids)` takes the bdlaws freshness watch's changed or missing ids: the official text moved but our
  copy has not been rebuilt yet, so re-checking would prove nothing.
- `rebuild_before(section)` and `--demo` build the s.46 demo from bdlaws' own amendment notes; nothing is typed.

    python -m ain.law_alerts                                   # scan the saved jobs against today's corpus
    python -m ain.law_alerts --demo BD-LABOUR-2006-s46 <job_id> --yes
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata

from ain import auth
from ain.models import AnalysisResult, LawChange, Section
from corpus.freshness import _norm

log = logging.getLogger("ain.law_alerts")

CORPUS, UPSTREAM, DEMO_REBUILT, DEMO_SIMULATED = "corpus", "upstream", "demo_rebuilt", "demo_simulated"
DEMO = (DEMO_REBUILT, DEMO_SIMULATED)
CHECKABLE = (CORPUS, *DEMO)  # changes a re-check can settle; an upstream one waits for the rebuild


def section_hash(s: Section) -> str:
    """The text after NFC and whitespace normalisation, the status and the first amendment note."""
    note = _norm(s.amendment_notes[0]) if s.amendment_notes else ""
    return hashlib.sha256(json.dumps([_norm(s.text), s.status, note], ensure_ascii=False).encode()).hexdigest()


def rows(result: AnalysisResult) -> list[tuple[str, str]]:
    out: dict[str, str] = {}
    for v in result.ledger:
        if v.section is not None:
            out.setdefault(v.claim.citation_id, section_hash(v.section))
    return sorted(out.items())


def index(result: AnalysisResult) -> None:
    """Called by save_result. It never blocks a save: a failure is logged."""
    try:
        auth.index_citations(result.job_id, rows(result))
    except Exception as e:  # noqa: BLE001
        log.warning("citation index failed for %s: %s", result.job_id, e)


def scan(corpus=None) -> int:
    """Compare every indexed citation with today's corpus. Returns the number of new `corpus` rows."""
    if corpus is None:
        from ain.retrieval import get_corpus

        corpus = get_corpus()
    keys = auth.law_change_keys()
    demo = {(j, c) for j, c, src in keys if src in DEMO}
    new = 0
    for r in auth.indexed_citations():
        job, cid = r["job_id"], r["citation_id"]
        if (job, cid) in demo:  # the demo row stands for this change already
            continue
        today = corpus.get(cid)
        if today is None or section_hash(today) != r["text_hash"]:
            new += auth.add_law_change(job, cid, CORPUS)
        elif (job, cid, CORPUS) in keys:  # the corpus went back to the checked text
            auth.clear_law_changes(job, (CORPUS,), [cid])
    return new


def mark_upstream(citation_ids: list[str]) -> int:
    return sum(auth.add_law_change(job, cid, UPSTREAM) for job, cid in auth.jobs_citing(citation_ids))


def changes_for(job_id: str, result: AnalysisResult | None = None) -> list[LawChange]:
    from ain.naming import label
    from ain.retrieval import get_corpus

    snap = {v.claim.citation_id: v.section for v in (result.ledger if result else []) if v.section is not None}
    out = []
    for r in auth.law_changes(job_id):
        sec = snap.get(r["citation_id"]) or get_corpus().get(r["citation_id"])
        name = label(sec) if sec else {"en": r["citation_id"], "bn": r["citation_id"]}
        out.append(LawChange(citation_id=r["citation_id"], source=r["source"], detected_at=r["detected_at"], name=name))
    return out


def backfill() -> int:
    """Index every saved job (one-off, and at startup when the index is empty). Running it twice is harmless."""
    from ain.orchestrator import load_result

    n = 0
    for job_id in auth.all_job_ids():
        try:
            r = load_result(job_id)
        except Exception as e:  # noqa: BLE001 - one unreadable result must not stop the rest
            log.warning("backfill: cannot read %s: %s", job_id, e)
            continue
        if r is not None:
            index(r)
            n += 1
    return n


# ---------------------------------------------------------------- the s.46 demo (spec 32 §5)

_BRACKET = re.compile(r"\[([^\[\]]+)\]")
_NOTE = re.compile(r"“(?P<new>[^”]+)”[^“]*“(?P<old>[^”]+)”[^“]*পরিবর্তে.*প্রতিস্থাপিত")


def _nfc(t: str) -> str:
    return unicodedata.normalize("NFC", t)


def rebuild_before(section: Section) -> str | None:
    """The text before the amendments bdlaws' notes record: each bracketed span becomes its note's old words.
    None unless every bracket pairs, in order, with a note whose new words it holds exactly."""
    spans = list(_BRACKET.finditer(section.text))
    notes = [_NOTE.search(_nfc(n)) for n in section.amendment_notes]
    if not spans or len(spans) != len(notes) or any(m is None for m in notes):
        return None
    out, at = [], 0
    for span, note in zip(spans, notes):
        if _nfc(span.group(1)).strip() != note["new"].strip():
            return None
        out += [section.text[at:span.start()], note["old"].strip()]
        at = span.end()
    return "".join(out) + section.text[at:]


def demo(citation_id: str, job_id: str, yes: bool, corpus=None) -> str | None:
    """Write a labelled simulated change into one saved job. Dev-only: a CLI command, never an API route."""
    from ain.orchestrator import load_result, save_result

    if corpus is None:
        from ain.retrieval import get_corpus

        corpus = get_corpus()
    today = corpus.get(citation_id)
    result = load_result(job_id)
    if today is None or result is None or not any(v.claim.citation_id == citation_id for v in result.ledger):
        raise SystemExit(f"{job_id} does not cite {citation_id}")
    old = rebuild_before(today)
    source = DEMO_REBUILT if old is not None else DEMO_SIMULATED
    print(f"job {job_id}: {citation_id} -> {source}"
          + (" (old wording rebuilt from the official amendment notes)" if old is not None else " (earlier wording not available)"))
    if not yes:
        print("dry run: add --yes to write it")
        return None
    if old is not None:
        for v in result.ledger:
            if v.claim.citation_id == citation_id:
                v.section = today.model_copy(update={"text": old, "amendment_notes": []})
        save_result(result)  # re-indexes with the rebuilt text's hash
    auth.add_law_change(job_id, citation_id, source)
    return source


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", nargs=2, metavar=("CITATION_ID", "JOB_ID"))
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--backfill", action="store_true")
    a = ap.parse_args()
    if a.demo:
        demo(a.demo[0], a.demo[1], a.yes)
        return
    if a.backfill or not auth.citations_count():
        print(f"indexed {backfill()} saved jobs")
    print(f"{scan()} new law changes")


if __name__ == "__main__":
    main()
