"""
neural_cloude/tool_cache.py

Cache tool-call OBSERVATIONS (not final text — final text still
generates fresh each time, so responses don't feel robotic/repeated)
keyed by (character_id, normalized message). If the same question comes
in again within the TTL, the ReAct tool loop (`agent.react.run()`,
normally 2-3 LLM calls: thought -> tool -> thought -> tool -> ...) is
skipped entirely, and the cached observations are reused directly —
this is the expensive/slow part per section on "cara ganti karater...
apakah bisa mempersingkat waktu" request: tool calls like
`get_time_context` for a question asked twice in a row shouldn't need
2-3 fresh LLM round-trips the second time.

Storage: pickle (.bin), one file per character, e.g.
`cache/tool_cache_alfa.bin`. Not JSON, because the cached value can
contain arbitrary Python objects returned by tool functions in the
future (not just strings) — pickle keeps this forward-compatible
without a schema migration each time a tool's return type changes.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

_DEFAULT_TTL_S = 3600  # 1 hour — long enough to catch "user re-asks in
                        # the same session", short enough that stale
                        # time/data-sensitive answers (get_time_context!)
                        # don't linger past their usefulness.
_MAX_ENTRIES_PER_CHAR = 200


def _normalize(message: str) -> str:
    """Case/whitespace/punctuation-insensitive so 'Cek jam?' and 'cek
    jam' hit the same cache entry."""
    m = message.strip().lower()
    m = re.sub(r"[^\w\s]", "", m)
    m = re.sub(r"\s+", " ", m)
    return m


@dataclass
class CacheEntry:
    observations: List[str]
    ts: float = field(default_factory=time.time)
    hits: int = 0


class ToolCache:
    def __init__(self, character_id: str, cache_dir: str = "cache", ttl_s: float = _DEFAULT_TTL_S):
        self._ttl_s = ttl_s
        os.makedirs(cache_dir, exist_ok=True)
        self._filepath = os.path.join(cache_dir, f"tool_cache_{character_id}.bin")
        self._lock = threading.Lock()
        self._data: Dict[str, CacheEntry] = self._load()

    def _load(self) -> Dict[str, CacheEntry]:
        if os.path.exists(self._filepath):
            try:
                with open(self._filepath, "rb") as f:
                    return pickle.load(f)
            except Exception:
                pass
        return {}

    def _save(self) -> None:
        try:
            with open(self._filepath, "wb") as f:
                pickle.dump(self._data, f)
        except Exception:
            pass

    def _key(self, message: str) -> str:
        norm = _normalize(message)
        return hashlib.md5(norm.encode("utf-8")).hexdigest()

    def get(self, message: str) -> Optional[List[str]]:
        key = self._key(message)
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            if time.time() - entry.ts > self._ttl_s:
                del self._data[key]
                return None
            entry.hits += 1
            return list(entry.observations)

    def put(self, message: str, observations: List[str]) -> None:
        if not observations:
            return
        key = self._key(message)
        with self._lock:
            self._data[key] = CacheEntry(observations=list(observations))
            if len(self._data) > _MAX_ENTRIES_PER_CHAR:
                # Evict oldest.
                oldest_key = min(self._data, key=lambda k: self._data[k].ts)
                del self._data[oldest_key]
            self._save()

    def stats(self) -> Dict:
        with self._lock:
            return {
                "entries": len(self._data),
                "total_hits": sum(e.hits for e in self._data.values()),
                "filepath": self._filepath,
            }
