"""The Railway deploy ships exactly what the server reads (scripts/railway_up.sh), and the server refuses to start
without the pinned BM25 statistics instead of quietly searching with fitted ones (spec 33 step 1.1)."""

import importlib
import json
import os
import pkgutil
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import ain
from ain import api, config, retrieval

# Windows: the bare name "bash" starts WSL's bash from System32, which has no Linux to run; take the one on PATH (Git Bash)
BASH = shutil.which("bash")
if BASH and "system32" in BASH.lower():
    BASH = None

# read at run time but not shipped on purpose: accounts, runs and the dense vectors (Railway serves BM25 only)
NOT_SHIPPED = {config.BACKEND, config.DATA_DIR, config.DB_FILE, config.RUNS_DIR, config.CACHE_DIR, config.EMBEDDINGS_FILE}


def _paths_the_server_reads() -> set[Path]:
    """Every module-level path in the ain package that points into backend/ and exists here."""
    found: set[Path] = set()
    for m in pkgutil.walk_packages(ain.__path__, "ain."):
        mod = importlib.import_module(m.name)
        for v in vars(mod).values():
            for p in v if isinstance(v, tuple) else (v,):
                if isinstance(p, Path) and p.is_relative_to(config.BACKEND) and p.exists() and p not in NOT_SHIPPED:
                    found.add(p)
    return found


def test_health_says_the_search_statistics_are_pinned():
    with TestClient(api.app) as client:
        h = client.get("/api/health").json()
    pin = json.loads(retrieval.BM25_PIN.read_text(encoding="utf-8"))
    assert h["bm25_pinned"] is True and h["bm25_pinned_sections"] == pin["sections"]
    assert h["bm25_pinned_sections"] <= h["corpus_sections"]


def test_a_missing_pin_file_stops_the_start(monkeypatch, tmp_path):
    monkeypatch.setattr(retrieval, "BM25_PIN", tmp_path / "bm25_pinned.json")
    retrieval.get_corpus.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="bm25_pinned.json is missing"):
            with TestClient(api.app):
                pass
        with pytest.raises(RuntimeError, match="bm25_pinned.json is missing"):
            retrieval.get_corpus()
    finally:
        retrieval.get_corpus.cache_clear()


@pytest.mark.skipif(BASH is None, reason="needs bash to run railway_up.sh")
def test_the_railway_stage_holds_every_file_the_server_reads(tmp_path):
    stage = tmp_path / "stage"
    subprocess.run([BASH, "scripts/railway_up.sh", "--stage-only", stage.as_posix()], cwd=config.BACKEND, check=True,
                   capture_output=True)
    missing = []
    for p in sorted(_paths_the_server_reads()):
        files = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
        missing += [str(f.relative_to(config.BACKEND)) for f in files if not (stage / f.relative_to(config.BACKEND)).exists()]
    assert (stage / "corpus" / "processed" / "bm25_pinned.json").exists()
    assert (stage / ".cache" / "llm").is_dir()
    assert not missing, f"railway_up.sh does not stage: {missing}"

    # the staged folder starts as a server on its own, with the pinned statistics
    env = {**os.environ, "PYTHONPATH": str(stage), "AIN_LLM_MODE": "fake", "AIN_DENSE": "0",
           "AIN_DATA_DIR": str(tmp_path / "data"), "AIN_DB": str(tmp_path / "data" / "ain.db"),
           "AIN_RUNS_DIR": str(tmp_path / "runs")}
    code = ("import json; from fastapi.testclient import TestClient; from ain import api\n"
            "with TestClient(api.app) as c: print(json.dumps(c.get('/api/health').json()))")
    out = subprocess.run([sys.executable, "-c", code], cwd=stage, env=env, check=True, capture_output=True, text=True)
    h = json.loads(out.stdout.strip().splitlines()[-1])
    assert h["bm25_pinned"] is True and h["corpus_sections"] == len(retrieval.get_corpus().sections)
