"""Static ack phrase bank.

This is the zero-latency source of truth for [response awal] text. The
LLM's job in the fast-classify chain is only to decide *which* line
fires (via category/variant) — it never generates the ack sentence
itself, so there's no generation latency contributed by the ack text.

Add more (character, category, variant) entries as you tune persona
voice; multiple options per key just add variety via random choice.
"""
from __future__ import annotations

import random
from typing import Optional

# key: (category, variant) -> list of candidate lines per character.
DEFAULT_BANK: dict[str, dict[tuple[int, int], list[str]]] = {
    "default": {
        (1, 0): ["Hmm, bentar ya, aku cek dulu.", "Oke, tunggu sebentar."],
        (1, 1): ["Aku cariin dulu ya datanya."],
        (2, 0): ["Ini agak butuh mikir nih, bentar ya.", "Tunggu sebentar, aku proses dulu."],
        (2, 1): ["Lagi aku kerjain, sabar ya."],
        (4, 0): ["Aku dengerin kok, cerita aja."],
    }
}


def pick_ack(
    character_id: str,
    category: int,
    variant: int = 0,
    bank: Optional[dict] = None,
) -> Optional[str]:
    bank = bank or DEFAULT_BANK
    char_bank = bank.get(character_id, bank.get("default", {}))
    options = char_bank.get((category, variant))
    if not options:
        options = bank.get("default", {}).get((category, variant))
    if not options:
        return None
    return random.choice(options)
