"""The sample gallery (spec 33 step 0.3): every sample carries the fields the Citizen and Counsel galleries group by."""

from collections import defaultdict

import pytest
from fastapi.testclient import TestClient

from ain import api, countries, naming
from ain.retrieval import get_corpus, nfc

FIELDS = {"group", "scenario", "variant", "primary", "country", "who", "shows", "proves", "featured", "new", "surfaces"}


def _l10n(v, langs=("bn", "en")) -> bool:
    return isinstance(v, dict) and all(isinstance(v.get(k), str) and v[k].strip() for k in langs)


def by_scenario() -> dict[str, list[dict]]:
    out = defaultdict(list)
    for s in api.SAMPLES:
        out[s["scenario"]].append(s)
    return out


@pytest.mark.parametrize("s", api.SAMPLES, ids=lambda s: s["id"])
def test_every_sample_has_the_gallery_fields(s):
    assert FIELDS <= set(s), FIELDS - set(s)
    assert "subtitle" not in s  # `shows` replaced it
    assert s["group"] in api.SAMPLE_GROUPS
    assert _l10n(s["title"]) and _l10n(s["who"]) and _l10n(s["shows"]) and _l10n(s["proves"], ("en",))
    assert s["variant"] is None or _l10n(s["variant"])
    assert isinstance(s["primary"], bool) and isinstance(s["featured"], bool) and isinstance(s["new"], bool)
    assert set(s["surfaces"]) <= {"citizen", "counsel"}
    assert s["surfaces"] or not s["new"]  # a hidden sample carries no badge
    assert (api.config.DEMO_DIR / "docs" / s["file"]).exists()


def test_one_featured_sample_one_primary_per_scenario():
    featured = [s for s in api.SAMPLES if s["featured"]]
    assert [s["id"] for s in featured] == ["migrant_photo"]
    assert "citizen" in featured[0]["surfaces"] and featured[0]["primary"]
    for scenario, entries in by_scenario().items():
        assert sum(s["primary"] for s in entries) == 1, scenario
        if len(entries) > 1:  # each variant has a pill label
            assert all(s["variant"] for s in entries), scenario
        # a row is one title, in one group and one country, shown on the same surfaces
        for key in ("group", "country", "title", "surfaces"):
            assert len({repr(s[key]) for s in entries}) == 1, (scenario, key)


def test_sample_country_is_in_the_registry_or_bangladesh():
    codes = {c.code for c in countries.load_countries()} | {"BD"}
    for s in api.SAMPLES:
        assert s["country"] in codes, s["id"]


def test_bangla_titles_and_shows_are_short():
    # only a guard: Gate 3 proves no title wraps and no `shows` line is cut at 390 px
    for s in api.SAMPLES:
        for key in ("title", "shows"):
            assert len(nfc(s[key]["bn"])) <= 32, (s["id"], key, len(nfc(s[key]["bn"])))


def test_a_sample_act_is_in_the_corpus_and_has_a_short_label():
    # Counsel's Law column reads the label from naming.SHORT_ACT; the act key must be one the corpus holds
    acts = {sec.act_key for sec in get_corpus().sections}
    named = [s for s in api.SAMPLES if "act" in s]
    assert [s["id"] for s in named] == ["migrant_sa_domestic", "rmg_epz"]  # the two samples that prove a regime switch
    for s in named:
        assert s["act"] in acts and s["act"] in naming.SHORT_ACT, s["id"]
        assert api.sample_law(s) == dict(zip(("en", "bn"), naming.SHORT_ACT[s["act"]]))


def test_control_is_counsel_only():
    assert next(s for s in api.SAMPLES if s["id"] == "control")["surfaces"] == ["counsel"]


def test_a_sample_that_is_not_warm_is_hidden_from_both_galleries():
    # spec 33 step 6.2: every other sample replays with 0 misses; show this one again once replay_check says so
    assert [s["id"] for s in api.SAMPLES if not s["surfaces"]] == ["migrant_mv"]


def test_samples_endpoint_sends_the_gallery_fields_and_no_file_names():
    with TestClient(api.app) as c:
        out = c.get("/api/samples").json()
    assert [s["id"] for s in out] == [s["id"] for s in api.SAMPLES]
    for s in out:
        assert FIELDS <= set(s) and "law" in s
        assert not {"file", "policy_file", "promises_file", "act"} & set(s)
    assert {s["id"]: s["law"] for s in out}["rmg_epz"]["en"] == naming.SHORT_ACT["BD-EPZLABOUR-2019"][0]
