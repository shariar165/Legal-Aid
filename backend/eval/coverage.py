"""Coverage report (spec 33 step 0.1): sections, registry figures, rule cells, samples and gold docs per destination.

    python -m eval.coverage                                                # markdown to stdout
    python -m eval.coverage --out ../docs/design/audit/coverage-<branch>.md
    python -m eval.coverage --json > coverage.json

The count itself lives in ain/coverage.py, so the live API (/api/coverage) serves the same numbers.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from ain import coverage


def _commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="write the markdown report here instead of stdout")
    ap.add_argument("--json", action="store_true", help="print the JSON report (the /api/coverage body) instead")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # ✓ and Bangla on a Windows console
    rep = coverage.report()
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        return
    commit = _commit()
    md = coverage.to_markdown(rep, f"Coverage at {commit}" if commit else "Coverage")
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
        print(f"wrote {a.out}")
    else:
        print(md)


if __name__ == "__main__":
    main()
