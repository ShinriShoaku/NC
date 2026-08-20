"""
memory/user.py — User Memory (section 12.2, persistent lifetime).
username, preferences, known habits, important facts, scheduled events.
Facade over legacy `memory.UserMemoryManager` / `UserMemory`.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from core.legacy_bridge import import_legacy
from memory.contract import MemoryStore


class UserMemoryStore(MemoryStore):
    def __init__(self, storage_dir: str = "memory", max_cache: int = 200) -> None:
        mem_mod = import_legacy("memory")
        self._impl = mem_mod.UserMemoryManager(storage_dir=storage_dir, max_cache=max_cache)

    def get(self, user_id: str, username: str):
        """Returns the legacy UserMemory object (rich API: add_info, romance_points, ...)."""
        return self._impl.get(user_id, username)

    def find_by_username(self, username: str):
        return self._impl.find_by_username(username)

    # --- MemoryStore contract -------------------------------------------------
    def read(self, key: str) -> Dict:
        um = self._impl.get(key, key)
        return um.get_context_lines() and {"context_lines": um.get_context_lines()} or {}

    def write(self, key: str, data: Dict) -> None:
        um = self._impl.get(key, key)
        if "info" in data:
            um.add_info(data["info"])
        if "note" in data:
            um.add_note(data["note"])
        um.save()
