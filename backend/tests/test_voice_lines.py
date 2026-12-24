"""The sentences recorded for the Bangla voice (spec 39) follow the playbook and the country registry by themselves."""

from functools import partial

import httpx
import pytest

from ain import countries
from ain.agents.risk_analyst import load_rules
from scripts import voice_lines
from scripts.voice_lines import fixed


def test_every_fixed_sentence_of_a_card_is_listed():
    lines = set(fixed())
    for rule in load_rules():
        for text in (rule.citizen_line["bn"], rule.action["bn"]):
            assert "{" in text or text in lines, f"{rule.id}: {text}"
    for country in countries.load_countries():  # "সৌদি আরবের আইনে …"
        assert any(country.of["bn"] in line for line in lines), country.code
    assert {"বিপদ কী", "কী করবেন", "শেষ তারিখ", "ফ্লাইটের আগে", "বড় কোনো বিপদ পাওয়া যায়নি।"} <= lines


def test_only_the_samples_a_worker_can_run_are_run(monkeypatch):
    """A hidden sample is not warm: running it on the site would spend the free quota for minutes."""
    asked = []

    def site(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/samples":
            shown = {"migrant_mv": [], "control": ["counsel"], "migrant_text": ["citizen", "counsel"]}
            return httpx.Response(200, json=[{"id": id, "surfaces": where} for id, where in shown.items()])
        asked.append(request.content)
        return httpx.Response(503)

    monkeypatch.setattr(httpx, "Client", partial(httpx.Client, transport=httpx.MockTransport(site)))
    with pytest.raises(httpx.HTTPStatusError):  # the first run it asks for
        list(voice_lines.samples("https://site"))
    assert asked == [b"sample_id=migrant_text"]
