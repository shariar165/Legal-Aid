"""The sentences recorded for the Bangla voice (spec 39) follow the playbook and the country registry by themselves."""

from ain import countries
from ain.agents.risk_analyst import load_rules
from scripts.voice_lines import fixed


def test_every_fixed_sentence_of_a_card_is_listed():
    lines = set(fixed())
    for rule in load_rules():
        for text in (rule.citizen_line["bn"], rule.action["bn"]):
            assert "{" in text or text in lines, f"{rule.id}: {text}"
    for country in countries.load_countries():  # "সৌদি আরবের আইনে …"
        assert any(country.of["bn"] in line for line in lines), country.code
    assert {"বিপদ কী", "কী করবেন", "শেষ তারিখ", "ফ্লাইটের আগে", "বড় কোনো বিপদ পাওয়া যায়নি।"} <= lines
