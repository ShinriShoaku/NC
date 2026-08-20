"""
character/manager.py
Thin facade over legacy `character_manager.CharacterManager`
(discovers/loads/saves character.json files under `characters/<id>/`).
Kept separate from character/profile.py so storage concerns (find the
right folder, read/write JSON) never leak into the Persona Engine.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from core.legacy_bridge import import_legacy, legacy_scope
from core.errors import CharacterNotFoundError


class CharacterManager:
    def __init__(self, char_dir: Optional[str] = None) -> None:
        cm_mod = import_legacy("character_manager")
        self._impl = cm_mod.CharacterManager(char_dir) if char_dir else cm_mod.CharacterManager()

    def load(self, character_id: str) -> Dict:
        """Loads character_id as the active character and returns its raw JSON dict."""
        with legacy_scope():
            ok = self._impl.load(character_id)
        if not ok:
            raise CharacterNotFoundError(f"Character '{character_id}' not found under {self._impl.dir}")
        return self._impl.character

    def list_ids(self) -> List[str]:
        return list(self._impl.list_characters())

    @property
    def active_id(self) -> Optional[str]:
        return self._impl.active

    @property
    def animations(self) -> List[str]:
        return self._impl.get_animations()

    @property
    def banter(self) -> List:
        return self._impl.banter

    @property
    def char_memory(self):
        """Legacy per-character persistent memory (character_memory.bin)."""
        return self._impl.char_memory
