"""
config/settings.py
Typed, single access-point for runtime configuration (Principle #6/#9).

Actual endpoint URLs/keys still live in `legacy/config.py` — that file
is intentionally .gitignored (it holds local LM Studio URLs, API keys)
so it stays a per-machine file rather than something this package can
safely own yet. This module is the seam: once you're ready, move the
real values into a new `config/settings.py`-owned source (e.g. a local
.env or .toml) and only this function needs to change — nothing that
calls `load_settings()` does.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.legacy_bridge import import_legacy


def _legacy_config():
    return import_legacy("config")


@dataclass
class Settings:
    storage_dir: str
    memory_dir: str
    model_memory_dir: str
    debug: bool
    max_history: int
    max_info: int
    max_notes: int
    max_gifts: int
    max_segments: int


def load_settings() -> Settings:
    cfg = _legacy_config()
    return Settings(
        storage_dir=cfg.STORAGE_DIR,
        memory_dir=cfg.MEMORY_DIR,
        model_memory_dir=cfg.MODEL_MEMORY_DIR,
        debug=cfg.DEBUG,
        max_history=cfg.MAX_HISTORY,
        max_info=cfg.MAX_INFO,
        max_notes=cfg.MAX_NOTES,
        max_gifts=cfg.MAX_GIFTS,
        max_segments=cfg.MAX_SEGMENTS,
    )
