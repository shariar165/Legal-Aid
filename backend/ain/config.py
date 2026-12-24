"""Paths, environment and model routing."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent
CORPUS_FILE = BACKEND / "corpus" / "processed" / "corpus.jsonl"
EMBEDDINGS_FILE = BACKEND / "corpus" / "processed" / "embeddings.npy"
PLAYBOOK_DIR = BACKEND / "ain" / "playbook"
DEMO_DIR = BACKEND / "demo"
OCR_CACHE_DIR = DEMO_DIR / "ocr_cache"
CACHE_DIR = BACKEND / ".cache"

load_dotenv(ROOT / ".env")

# user data: accounts/sessions DB, the at-rest encryption key, and the encrypted analysis results
DATA_DIR = Path(os.getenv("AIN_DATA_DIR") or BACKEND / ".data")
DB_FILE = Path(os.getenv("AIN_DB") or DATA_DIR / "ain.db")
RUNS_DIR = Path(os.getenv("AIN_RUNS_DIR") or BACKEND / "runs")


@dataclass(frozen=True)
class RoleConfig:
    role: str
    provider: str
    model: str
    fallbacks: tuple[str, ...] = ()  # same-provider alternates (OpenRouter `models` routing)
    backup: RoleConfig | None = None  # the other provider, when this one has no key or is exhausted
    # (provider, model) pairs whose cached answers the role may replay, labelled "recorded", but that are never called
    # (spec 34.3b): a seat's earlier model, so its warmed answers survive a routing change without a night warm
    replay_only: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    key_env: str
    rpm: int = 30
    max_parallel: int = 0  # concurrent calls per model; 0 = no limit beyond the per-job semaphore
    free_only: bool = False
    reasoning: dict | None = None
    max_tokens_floor: int = 0  # reasoning models spend part of max_tokens thinking
    tpm: int = 0  # tokens per minute per model; 0 = no token pacing

    @property
    def api_key(self) -> str | None:
        return os.getenv(self.key_env) or None


class ConfigError(ValueError):
    pass


def is_free_model(model: str) -> bool:
    return model.endswith(":free") or model == "openrouter/free"


# Model families, matched on the model name: two judges from one family share training data and blind spots.
FAMILIES = ("gpt-oss", "qwen", "llama", "gemma", "gemini", "claude", "deepseek", "mistral", "dots", "xing", "allam", "nemotron", "glm", "kimi")


def model_family(model: str) -> str:
    name = model.lower().split("/")[-1]
    return next((f for f in FAMILIES if f in name), model.lower().split("/")[0])


def validate(raw: dict) -> None:
    """Refuse a routing table that could spend money on a free-only provider."""
    providers = raw["providers"]
    for name, r in raw["roles"].items():
        for entry in (r, r.get("backup")):
            if not entry:
                continue
            prov = entry.get("provider")
            if prov not in providers:
                raise ConfigError(f"role '{name}': unknown provider '{prov}'")
            if providers[prov].get("free_only"):
                paid = [m for m in (entry["model"], *(entry.get("fallbacks") or ())) if not is_free_model(m)]
                if paid:
                    raise ConfigError(f"role '{name}': {prov} is free-only, but {', '.join(paid)} is not a free model")
        live = {(e["provider"], m) for e in (r, r.get("backup")) if e for m in (e["model"], *(e.get("fallbacks") or ()))}
        for entry in r.get("replay_only") or ():
            if entry.get("provider") not in providers:
                raise ConfigError(f"role '{name}': replay_only names unknown provider '{entry.get('provider')}'")
            if (entry["provider"], entry["model"]) in live:  # it would be called anyway, and its answers mislabelled
                raise ConfigError(f"role '{name}': {entry['provider']}/{entry['model']} is both a live route and replay_only")


@lru_cache
def _raw() -> dict:
    with open(BACKEND / "ain" / "config.yaml", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    validate(raw)
    return raw


def _role(name: str, r: dict) -> RoleConfig:
    backup = r.get("backup")
    return RoleConfig(
        role=name,
        provider=r["provider"],
        model=r["model"],
        fallbacks=tuple(r.get("fallbacks") or ()),
        backup=_role(name, backup) if backup else None,
        replay_only=tuple((e["provider"], e["model"]) for e in r.get("replay_only") or ()),
    )


def role(name: str) -> RoleConfig:
    return _role(name, _raw()["roles"][name])


def role_names() -> list[str]:
    return list(_raw()["roles"])


def provider(name: str) -> ProviderConfig:
    p = _raw()["providers"][name]
    return ProviderConfig(
        name=name,
        base_url=p["base_url"],
        key_env=p["key_env"],
        rpm=int(p.get("rpm", 30)),
        max_parallel=int(p.get("max_parallel", 0)),
        free_only=bool(p.get("free_only")),
        reasoning=p.get("reasoning"),
        max_tokens_floor=int(p.get("max_tokens_floor", 0)),
        tpm=int(p.get("tpm", 0)),
    )


def bench_severities() -> set[str]:
    return set(_raw()["bench"]["severities"])


def bench_settings() -> dict:
    return dict(_raw()["bench"])


def council_settings() -> dict:
    return dict(_raw()["council"])


def ledger_enabled() -> bool:
    """Four Ledgers: `ledger.enabled` in config.yaml (off), unless AIN_LEDGER=1 or 0 overrides it for this process.
    Anything else in AIN_LEDGER is refused, so a typo on a deployment cannot quietly leave the feature off."""
    env = (os.getenv("AIN_LEDGER") or "").strip()
    if env in ("1", "0"):
        return env == "1"
    if env:
        raise ConfigError(f"AIN_LEDGER must be 1 or 0, not {env!r}")
    return bool((_raw().get("ledger") or {}).get("enabled"))


def alerts_enabled() -> bool:
    """Law-change alerts (spec 32): `alerts.enabled` in config.yaml (off), unless AIN_ALERTS=1 or 0 overrides it. While
    off, the citation index and the startup scan still run, so turning it on flags older analyses too."""
    env = (os.getenv("AIN_ALERTS") or "").strip()
    if env in ("1", "0"):
        return env == "1"
    if env:
        raise ConfigError(f"AIN_ALERTS must be 1 or 0, not {env!r}")
    return bool((_raw().get("alerts") or {}).get("enabled"))


def overlap_verify() -> bool:
    """`pipeline.overlap_verify`: start verifying the playbook's claims before the Adversary has finished (spec 29 step 4.2)."""
    return bool((_raw().get("pipeline") or {}).get("overlap_verify"))


@dataclass(frozen=True)
class Scheduler:
    """`scheduler:` in config.yaml (spec 34.2): how the LLM layer spends the free tier. Each switch is cache-neutral, and
    turning it off gives back the behaviour before spec 34.2. All off is `Scheduler.off()`."""

    slot_after_wait: bool = True  # (a) take a concurrency slot only to send, never while waiting for a rate limit
    rpm_per_model: tuple[str, ...] = ("groq",)  # (b) providers whose requests-per-minute limit is per model
    true_up_tokens: bool = True  # (c) reserve the expected output once; settle on the provider's own usage
    cooldown_s: float = 600.0  # (d) a free OpenRouter model that answers 429 sits out this long; 0 = off
    slow_after_s: float = 90.0  # (e) such a model that has not answered by then is left for the next route, and cools like (d); 0 = off

    @classmethod
    def off(cls) -> "Scheduler":
        return cls(slot_after_wait=False, rpm_per_model=(), true_up_tokens=False, cooldown_s=0.0, slow_after_s=0.0)


def scheduler() -> Scheduler:
    s = _raw().get("scheduler") or {}
    d = Scheduler()
    return Scheduler(
        slot_after_wait=bool(s.get("slot_after_wait", d.slot_after_wait)),
        rpm_per_model=tuple(s.get("rpm_per_model", d.rpm_per_model) or ()),
        true_up_tokens=bool(s.get("true_up_tokens", d.true_up_tokens)),
        cooldown_s=float(s.get("cooldown_s", d.cooldown_s) or 0),
        slow_after_s=float(s.get("slow_after_s", d.slow_after_s) or 0),
    )


def ocr_confirm_floor(engine: str | None) -> float:
    """Salary confidence under which the worker confirms the figure, per OCR engine (spec 28); 0.9 if unlisted."""
    floors = ((_raw().get("ocr") or {}).get("confirm_floor") or {})
    return float(floors.get(engine or "easyocr", 0.9))


def quote_threshold() -> int:
    return int(_raw()["verifier"]["quote_fidelity_threshold"])


def llm_mode() -> str:
    """live | replay | fake. Defaults to live when any key is configured, else fake. Anything else is refused: a typo
    ("repaly") used to run live and spend the quota."""
    mode = (os.getenv("AIN_LLM_MODE") or "").strip().lower()
    if mode in ("live", "replay", "fake"):
        return mode
    if mode:
        raise ConfigError(f"AIN_LLM_MODE must be live, replay or fake, not {mode!r}")
    has_key = any(provider(p).api_key for p in ("groq", "openrouter"))
    return "live" if has_key else "fake"


MODE_RANK = {"fake": 0, "replay": 1, "live": 2}  # what a mode may spend: fake nothing, replay the cache, live quota


def allowed_mode(requested: str | None) -> str:
    """The mode a request or a saved result may run in: it can lower the server's mode, never raise it.
    So a client cannot force live calls on a replay server, and an old live result does not go live again."""
    server = llm_mode()
    if not requested or MODE_RANK.get(requested, 99) > MODE_RANK.get(server, 2):
        return server
    return requested


def dense_enabled() -> bool:
    return os.getenv("AIN_DENSE", "1") != "0"


def cors_origins() -> list[str]:
    """Browser origins allowed to call the API with the session cookie."""
    raw = os.getenv("AIN_CORS") or "http://localhost:3000,http://127.0.0.1:3000"
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


def cookie_secure() -> bool:
    return os.getenv("AIN_COOKIE_SECURE", "0") == "1"
