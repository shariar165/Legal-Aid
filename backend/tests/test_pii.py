import random
import time

import pytest

from ain.agents.pii import find_pii, redact, rehydrate
from ain.llm import LLM, PIILeakError
from ain.orchestrator import new_job, run_pipeline
from tests.conftest import RecordingLLM

SAMPLE = """Worker's Name: Mohammad Karim Uddin
কর্মীর নাম: মোঃ করিম উদ্দিন
Passport No: EB0123456
NID No: 1987654321
Mobile: +8801712345678
Alt mobile: ০১৮১২৩৪৫৬৭৮
Email: karim.uddin@example.com
Permanent Address: Village Char Kalia, District Bhola
Salary RM 1,200 per month for 12 months."""


def test_identifiers_are_redacted():
    r = redact(SAMPLE)
    for secret in ("Karim Uddin", "করিম উদ্দিন", "EB0123456", "1987654321", "+8801712345678", "০১৮১২৩৪৫৬৭৮", "karim.uddin@example.com", "Char Kalia"):
        assert secret not in r.text, secret
    kinds = {x.kind for x in r.redactions}
    assert {"NAME", "PASSPORT", "NID", "PHONE", "EMAIL", "ADDRESS"} <= kinds
    assert find_pii(r.text) == []


def test_money_and_terms_survive_redaction():
    r = redact(SAMPLE)
    assert "RM 1,200" in r.text and "12 months" in r.text


def test_same_value_same_placeholder_and_round_trip():
    text = "Passport No: EB0123456. Later: EB0123456 is kept by the employer."
    r = redact(text)
    assert r.text.count("[PASSPORT_1]") == 2
    assert rehydrate(r.text, r.mapping) == text


async def test_llm_blocks_unredacted_payload():
    llm = LLM(mode="fake")
    with pytest.raises(PIILeakError):
        await llm.json(role="fast", system="x", user="Passport No: EB0123456", task="t", agent="test", fake=lambda: {})
    assert llm.blocked == 1


# ------------------------------------------------------------------ spec 37: what a Bangladeshi or Gulf form really looks like


@pytest.mark.parametrize(
    ("text", "secrets"),
    [
        ("নামঃ মোঃ করিম উদ্দিন\nপিতাঃ আব্দুল জলিল\nগ্রামঃ চর কালিয়া, ডাকঘরঃ কালিয়া", ["করিম", "জলিল", "কালিয়া"]),  # a visarga for the colon
        ("পিতা: আব্দুল জলিল\nমাতা: রহিমা বেগম", ["জলিল", "রহিমা"]),
        ("Name (as in passport): KARIM UDDIN", ["KARIM"]),
        ("Name\nKarim Uddin\nPassport No\nEB0123456", ["Karim", "EB0123456"]),
        ("Name | Karim Uddin | Date of Birth | 12/03/1990", ["Karim", "1990"]),
        ("The Worker, Karim Uddin, holder of Passport No. A01234567, son of Abdul Jalil of Bhola", ["Karim", "A01234567", "Jalil"]),
        ("Phone: +966 50 123 4567, 0501234567, +971-50-123-4567, +65 9123 4567", ["123", "9123"]),
        ("Mobile: 01712 345 678 or +880-1712-345-678", ["345"]),
        ("Emergency contact: Fatema Begum", ["Fatema"]),
        ("IBAN: SA03 8000 0000 6080 1016 7519", ["8000", "7519"]),
        ("Emirates ID: 784-1990-1234567-1, Civil ID No. 290010112345", ["784", "290010112345"]),
        ("DOB 12/03/2001; Date of Birth 12 March 1990", ["2001", "1990"]),
        ("Vill: Char Kalia, P.O: Kalia, Dist: Bhola", ["Kalia", "Bhola"]),
        ("His NID is 1987654321, as shown.", ["1987654321"]),
        ("কর্মী মোঃ করিম উদ্দিন মালয়েশিয়ায় কাজ করবেন। করিম উদ্দিনের বেতন RM 1,200।", ["করিম"]),  # a title, and the name again without it
        ("মোসাঃ রহিমা বেগমের পাসপোর্ট মালিক রাখবেন", ["রহিমা", "বেগম"]),
    ],
)
def test_identity_lines_as_people_write_them(text, secrets):
    r = redact(text)
    for s in secrets:
        assert s not in r.text, r.text
    assert find_pii(r.text) == [] and rehydrate(r.text, r.mapping) == text


@pytest.mark.parametrize(
    ("text", "name", "kept"),
    [
        ("Contract between Golden Star Sdn Bhd and KARIM UDDIN.\nKarim  Uddin's passport is kept.\nName: Karim Uddin", "karim", "Golden Star Sdn Bhd"),
        ("Md. Karim Uddin agrees. Later Karim Uddin pays the fee.", "karim", "pays the fee"),
        ("করিম উদ্দিনের বেতন RM 1,200।\nনাম: মোঃ করিম উদ্দিন", "করিম", "ের বেতন RM 1,200"),
        ("Name: Karim Uddin Father's Name: Abdul Jalil\nAbdul Jalil signs for him.", "jalil", "signs for him"),  # a PDF that ran two fields together
    ],
)
def test_a_name_read_once_is_hidden_wherever_it_stands(text, name, kept):
    r = redact(text)
    assert name not in r.text.lower() and kept in r.text, r.text
    assert rehydrate(r.text, r.mapping) == text


@pytest.mark.parametrize("line", ["Golden Star Trading pays the salary.", "The Machine Operator works 12 hours.", "The Employer Representative keeps the passport."])
def test_a_label_for_something_else_hides_no_term_of_the_contract(line):
    r = redact(f"Company Name: Golden Star Trading\nJob name: Machine Operator\nName: Employer Representative\n{line}")
    assert r.text.endswith(line), r.text


async def test_a_name_from_the_signature_reaches_no_model():
    """The clauses go to the models one by one, and in most of them the name has no label."""
    text = ("EMPLOYMENT CONTRACT\nBetween Golden Star Sdn Bhd and Karim Uddin, recruited in Dhaka.\n1. Position. Karim Uddin works as an operator in Selangor, Malaysia.\n"
            "2. Salary. The basic salary of Karim Uddin is RM 1,200 per month.\n3. Passport. The Employer keeps the passport of KARIM UDDIN.\nSigned\nName: Karim Uddin\n")
    llm = RecordingLLM()
    r = await run_pipeline(new_job("x.txt"), text.encode(), "x.txt", llm=llm)
    sent = "\n".join(p["user"] + p["system"] for p in llm.payloads)
    assert "passport of [NAME_" in sent and "karim" not in sent.lower()
    assert "karim" not in r.model_dump_json().lower()  # nor the saved result, which keeps the text as the models saw it


@pytest.mark.parametrize(
    "text",
    ["Name: " + "_" * 90 + "\nAddress: " + "_" * 150 + "\nPassport No: ______", "Name: " + "." * 80, "Date of Birth: " + "_" * 60,
     "Name: Karim Uddin who has worked for the company for many years and is a citizen of Bangladesh by birth"],
)
def test_a_long_or_blank_form_line_never_blocks_the_whole_job(text):
    """A pattern used to stop after 60 characters: the guard then found the rest, and refused every model call of the job."""
    assert find_pii(redact(text).text) == []


@pytest.mark.parametrize("text", ["ভিকটিমের নাম-ঠিকানা প্রকাশ করা যাইবে না", "পিতা-মাতার সম্মতি", "Any Worker holding a valid permit may stay.", "Name\nBasic Salary",
                                  "RM 1,200, SAR 4,800 and BDT 1,234,567,890", "Clause 2.10 and 12 months", "visa costs of RM 3,000", "from 2026 to 2028",
                                  "জনাব আপনার চুক্তি দেখুন", "মোটামুটি কাজ"])
def test_what_is_not_a_person_stays(text):
    assert redact(text).text == text


def test_no_section_of_the_corpus_looks_like_personal_data(corpus):
    """The guard reads whole prompts, so a law it takes for a name ("নাম-ঠিকানা") blocks every call that quotes it."""
    assert [s.citation_id for s in corpus.sections if find_pii(f"{s.act_en}\n{s.heading}\n{s.text}")] == []


def test_redaction_always_leaves_nothing_for_the_guard():
    """Labels, values and separators in any order: the guard must never find what the shield left."""
    labels = ["Name", "Father's Name", "নামঃ", "পিতা", "Address", "ঠিকানা", "Passport No", "NID", "Mobile", "DOB", "Visa No", "son of", "holder of"]
    values = ["Karim Uddin", "MD. ABDUL JALIL MIAH", "মোঃ করিম", "_" * 70, "EB0123456", "+966 50 123 4567", "1987654321", "12/03/1990", "Village X, Post Y", "RM 1,200", "[NAME_1]", ""]
    rnd = random.Random(37)
    for _ in range(3000):
        text = "".join(rnd.choice(labels) + rnd.choice([": ", " - ", " ", " | ", "\n"]) + rnd.choice(values) + rnd.choice(["\n", ", ", " ", "; "]) for _ in range(4))
        assert find_pii(redact(text).text) == [], text


def test_hostile_text_cannot_hold_the_server():
    t = time.perf_counter()
    for text in ("A" * 60_000, "Name" * 15_000, "1 " * 30_000, "a." * 30_000, "Aa " * 20_000):
        redact(text)
    assert time.perf_counter() - t < 5  # the time grew with the square of the length
