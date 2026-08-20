"""
memory/character.py — Character Memory (section 12.3, persistent lifetime).
character preferences, relationship events, important user interactions,
story progression, character state. Facade over legacy `character_memory`.
"""
from __future__ import annotations

from typing import Dict, Optional

from core.legacy_bridge import import_legacy, legacy_scope
from memory.contract import MemoryStore


class CharacterMemoryStore(MemoryStore):
    def __init__(self, char_dir: Optional[str] = None) -> None:
        self._mod = import_legacy("character_memory")
        self._char_dir = char_dir

    def load(self, character_id: str, character_json: Dict):
        with legacy_scope():
            return self._mod.load(character_id, character_json, char_dir=self._char_dir)

    def save(self, cm) -> None:
        with legacy_scope():
            self._mod.save(cm, char_dir=self._char_dir)

    def exists(self, character_id: str) -> bool:
        with legacy_scope():
            return self._mod.exists(character_id, char_dir=self._char_dir)

    # --- MemoryStore contract -------------------------------------------------
    def read(self, key: str) -> Dict:
        if not self.exists(key):
            return {}
        cm = self._mod.load(key, {}, char_dir=self._char_dir)
        return getattr(cm, "__dict__", {})

    def write(self, key: str, data: Dict) -> None:
        raise NotImplementedError(
            "Character memory is written via the CharacterMemory object's own "
            "methods (see legacy/character_memory.py) — load() it first."
        )
