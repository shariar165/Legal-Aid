"""Spec 33 step 3.5: /docs carries no count that can go stale without a test noticing."""

import re

import yaml

from ain import config

PAGE = config.BACKEND.parent / "web" / "src" / "app" / "docs" / "page.tsx"


def test_the_trap_set_size_on_docs_matches_the_file():
    traps = yaml.safe_load((config.BACKEND / "eval" / "bench_traps.yaml").read_text(encoding="utf-8"))
    m = re.search(r"(\d+) claim/statute pairs", PAGE.read_text(encoding="utf-8"))
    assert m and int(m.group(1)) == len(traps)


def test_docs_types_no_test_or_spec_count():
    text = PAGE.read_text(encoding="utf-8")
    assert not re.search(r"\d+ pytest tests|All \d+ are in", text)
