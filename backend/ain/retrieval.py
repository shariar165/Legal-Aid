"""Corpus store + hybrid retrieval (BM25 over EN/BN tokens, multilingual-e5 dense vectors, RRF fusion).

Contracts are usually English while most BD statutes are Bangla, so lexical search alone
cannot bridge the languages; the dense model (intfloat/multilingual-e5-small) does.
Dense search is optional (AIN_DENSE=0 or missing embeddings -> BM25 only).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from ain import config
from ain.models import Section

TOKEN_RE = re.compile(r"[a-z0-9ঀ-৿]+")
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
EMBED_MODEL = "intfloat/multilingual-e5-small"
STOP = {"the", "of", "and", "or", "to", "in", "a", "an", "any", "by", "for", "be", "is", "shall", "such", "as", "on", "with", "that", "this", "which", "under"}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower().translate(BN_DIGITS)) if t not in STOP]


def corpus_hash() -> str:
    return hashlib.sha256(config.CORPUS_FILE.read_bytes()).hexdigest()[:16]


# BM25's corpus statistics, held at a snapshot (spec 33 step 1.1). Fitted on the whole corpus, a new section changes
# the average length and every token's IDF, so every pack's scores shift a little, a near tie flips, and a sample of
# another country searches up a different list: its replay cache keys move. Pinned, a section added to one pack leaves
# every other pack's ranking exactly as it was. Re-pin (`python -m ain.retrieval --pin-bm25`) only together with a
# planned re-warm of every sample (AGENTS.md).
BM25_PIN = config.CORPUS_FILE.with_name("bm25_pinned.json")


def bm25_stats(sections: list[Section]) -> dict:
    bm = BM25Okapi([tokenize(f"{s.heading} {s.heading} {s.text}") for s in sections])
    return {"sections": len(sections), "avgdl": bm.avgdl, "idf": dict(sorted(bm.idf.items()))}


def pin_bm25(bm: BM25Okapi, pin: dict) -> None:
    """Score with the pinned average length and IDF. A token the snapshot lacks keeps its fitted IDF: it occurs only in
    sections added since, so it can only rank those."""
    bm.avgdl = pin["avgdl"]
    bm.idf = {**bm.idf, **pin["idf"]}


class Corpus:
    def __init__(self, sections: list[Section]):
        self.sections = sections
        self.by_id = {s.citation_id: s for s in sections}
        self._bm25 = BM25Okapi([tokenize(f"{s.heading} {s.heading} {s.text}") for s in sections])
        self._emb: np.ndarray | None = None
        self.bm25_pinned_sections: int | None = None  # set by get_corpus: the corpus size the statistics come from
        self._model = None
        if config.dense_enabled() and config.EMBEDDINGS_FILE.exists():
            meta = config.EMBEDDINGS_FILE.with_suffix(".json")
            if meta.exists() and json.loads(meta.read_text())["corpus_hash"] == corpus_hash():
                self._emb = np.load(config.EMBEDDINGS_FILE)

    # ------------------------------------------------------------- lookup
    def get(self, citation_id: str) -> Section | None:
        return self.by_id.get(citation_id)

    def __contains__(self, citation_id: str) -> bool:
        return citation_id in self.by_id

    # ------------------------------------------------------------- search
    @property
    def dense_ready(self) -> bool:
        return self._emb is not None

    def _encoder(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(EMBED_MODEL, device="cpu")
        return self._model

    def search(self, query: str, packs: set[str] | None = None, k: int = 8, include_repealed: bool = True) -> list[tuple[Section, float]]:
        idx = [i for i, s in enumerate(self.sections) if (not packs or set(s.packs) & packs) and (include_repealed or s.status != "repealed")]
        if not idx:
            return []
        ranks: dict[int, float] = {}
        bm = self._bm25.get_scores(tokenize(query))
        for r, i in enumerate(sorted(idx, key=lambda i: -bm[i])[: k * 4]):
            if bm[i] > 0:
                ranks[i] = ranks.get(i, 0.0) + 1.0 / (60 + r)
        if self._emb is not None:
            q = self._encoder().encode([f"query: {query}"], normalize_embeddings=True)[0]
            sims = self._emb[idx] @ q
            for r, j in enumerate(np.argsort(-sims)[: k * 4]):
                i = idx[j]
                ranks[i] = ranks.get(i, 0.0) + 1.0 / (60 + r)
        best = sorted(ranks.items(), key=lambda x: -x[1])[:k]
        return [(self.sections[i], score) for i, score in best]

    # ------------------------------------------------------------- recursive cross-references
    XREF_RE = re.compile(r"(?:section|sections|s\.|ধারা)\s*([0-9০-৯]+[A-Za-zকখগ]?)", re.I)

    def cross_refs(self, section: Section, limit: int = 4) -> list[Section]:
        """Sections of the same act referenced inside this section's text ("ধারা ১২৫", "section 28")."""
        out: list[Section] = []
        for raw in self.XREF_RE.findall(section.text):
            no = raw.translate(BN_DIGITS).replace("ক", "A").replace("খ", "B").replace("গ", "C").upper()
            ref = self.by_id.get(f"{section.act_key}-s{no}")
            if ref and ref.citation_id != section.citation_id and ref not in out:
                out.append(ref)
            if len(out) >= limit:
                break
        return out


def nfc(text: str) -> str:
    """Bangla letters such as য় / ড় exist both composed and decomposed; compare everything in NFC."""
    return unicodedata.normalize("NFC", text)


def _load_sections() -> list[Section]:
    out = []
    for line in config.CORPUS_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            rec["text"], rec["heading"] = nfc(rec["text"]), nfc(rec["heading"])
            out.append(Section(**rec))
    return out


class CorpusOverlay:
    """One job's view of the corpus: the shared statutes plus sections that exist only for this job
    (the clauses of an uploaded employer policy). Extra sections resolve by citation_id, so the verifier
    checks quotes against them like any statute, but they are not searched: the agents that need them
    get them directly."""

    def __init__(self, base: Corpus, extra: list[Section]):
        self._base = base
        self.extra = {s.citation_id: s for s in extra}

    def get(self, citation_id: str) -> Section | None:
        return self.extra.get(citation_id) or self._base.get(citation_id)

    def __contains__(self, citation_id: str) -> bool:
        return citation_id in self.extra or citation_id in self._base

    def __getattr__(self, name: str):
        return getattr(self._base, name)


@lru_cache
def get_corpus() -> Corpus:
    """The corpus file's sections, searched with the pinned BM25 statistics. A missing pin file is an error, not a
    quiet fallback to fitted statistics: those would move every sample's search away from its warmed cache."""
    corpus = Corpus(_load_sections())
    pin = read_bm25_pin()
    pin_bm25(corpus._bm25, pin)
    corpus.bm25_pinned_sections = pin["sections"]
    return corpus


def read_bm25_pin() -> dict:
    if not BM25_PIN.exists():
        raise RuntimeError(f"{BM25_PIN.name} is missing next to {config.CORPUS_FILE.name}: search would not match the "
                           "warmed cache (build it only with a planned re-warm: python -m ain.retrieval --pin-bm25)")
    return json.loads(BM25_PIN.read_text(encoding="utf-8"))


def passage(s: Section) -> str:
    return f"passage: {s.act_en} s.{s.section} {s.heading}. {s.text[:1500]}"


def passage_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def build_embeddings() -> None:
    """Encode the corpus for dense search and store the vectors next to it.

    The meta file keeps one key per row (a hash of the encoded passage), so a rebuild reuses every vector whose
    passage did not change and encodes only new or edited sections. They are encoded one at a time: a full batch
    run needs more memory than small machines have."""
    from sentence_transformers import SentenceTransformer

    sections = _load_sections()
    texts = [passage(s) for s in sections]
    keys = [passage_key(t) for t in texts]
    meta_file = config.EMBEDDINGS_FILE.with_suffix(".json")
    old: dict[str, np.ndarray] = {}
    if config.EMBEDDINGS_FILE.exists() and meta_file.exists():
        meta = json.loads(meta_file.read_text())
        if meta.get("model") == EMBED_MODEL and meta.get("keys"):
            old = dict(zip(meta["keys"], np.load(config.EMBEDDINGS_FILE)))
    todo = [i for i, k in enumerate(keys) if k not in old]
    if todo:
        model = SentenceTransformer(EMBED_MODEL, device="cpu")
        fresh = model.encode([texts[i] for i in todo], batch_size=1, normalize_embeddings=True, show_progress_bar=True)
        old.update({keys[i]: v for i, v in zip(todo, fresh)})
    emb = np.stack([old[k] for k in keys]).astype(np.float32)
    np.save(config.EMBEDDINGS_FILE, emb)
    meta_file.write_text(json.dumps({"model": EMBED_MODEL, "corpus_hash": corpus_hash(), "n": len(sections), "keys": keys}))
    print(f"embedded {len(sections)} sections ({len(todo)} encoded, {len(sections) - len(todo)} reused) -> {config.EMBEDDINGS_FILE}")


def append_bm25_pin(pin: dict, sections: list[Section]) -> int:
    """Add to the pin the tokens it lacks, at their IDF fitted over `sections`, and change nothing else. Run on the corpus
    that is live (before a pack is added), it changes no score there: those tokens already score with exactly these values.
    It freezes them, so a pack added later cannot shift them (spec 33 step 1.2)."""
    fitted = bm25_stats(sections)["idf"]
    new = {t: v for t, v in fitted.items() if t not in pin["idf"]}
    pin["idf"] = dict(sorted({**pin["idf"], **new}.items()))
    return len(new)


if __name__ == "__main__":
    if "--pin-bm25" in sys.argv and "--append" in sys.argv:  # no re-warm needed: prove it with the replay check (rule 9)
        pin = read_bm25_pin()
        n = append_bm25_pin(pin, _load_sections())
        BM25_PIN.write_text(json.dumps(pin, ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"appended {n} tokens to the BM25 pin of {pin['sections']} sections ({len(pin['idf'])} tokens) -> {BM25_PIN}")
    elif "--pin-bm25" in sys.argv:  # only with a planned full re-warm: it moves every sample's retrieval
        stats = bm25_stats(_load_sections())
        BM25_PIN.write_text(json.dumps(stats, ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"pinned BM25 statistics of {stats['sections']} sections ({len(stats['idf'])} tokens) -> {BM25_PIN}")
    else:
        build_embeddings()
