"""
memory/contract.py
The "satu kontrak yang jelas" (Principle #6) that memory/user.py,
memory/character.py, memory/conversation.py and memory/session.py all
implement. Four categories only (section 12) — no ad-hoc extra stores.

Anything reading/writing memory outside this contract (a new
`*.memory.json` file with a bespoke shape, a new `character_memory.bin`
variant, etc.) is exactly the "Multi-storage" anti-pattern flagged in
section 27 and should not be added without updating this contract.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict


class MemoryStore(ABC):
    """Implemented by UserMemoryStore, CharacterMemoryStore, etc."""

    @abstractmethod
    def read(self, key: str) -> Dict[str, Any]:
        ...

    @abstractmethod
    def write(self, key: str, data: Dict[str, Any]) -> None:
        ...
