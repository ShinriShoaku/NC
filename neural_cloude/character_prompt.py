"""Loads a `character.json` (the old L2D persona/prompt definitions) and
builds the `context_and_directive` string for `soul_generator.generate_soul_jp`
— reusing the character's existing `soul_final_system` directive (persona,
tone, anti-hallucination rules, output format constraints) exactly as
written, with only the JP-output instruction appended on top by
`generate_soul_jp` itself (see `soul_generator.SOUL_PROMPT_SUFFIX`).

This does NOT reproduce the old pipeline's multi-pass prompt assembly
(cmd_interpret -> identity_merge -> soul) — that logic lives in
`agent_core.py`/`context_composer.py` and can still run as-is upstream.
This module just needs the FINAL system directive + assembled context to
hand to JP-first generation, which is exactly what `soul_final_system`
plus `[Memory Context]`/`[HISTORY]`/`[Chat]` blocks already are, per its
own format documented inside character.json itself.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict


def load_character(character_json_path: "str | Path") -> Dict:
    return json.loads(Path(character_json_path).read_text(encoding="utf-8"))


def build_context_and_directive(
    character: Dict,
    current_message: str,
    username: str,
    memory_context: str = "",
    history_block: str = "",
) -> str:
    """Assembles [SYSTEM CORE DIRECTIVE] + [Memory Context] + [HISTORY] +
    [Chat] blocks exactly as `character["prompts"]["soul_final_system"]`
    expects (see the format section documented at the end of that
    string in character.json) — ready to pass straight into
    `soul_generator.generate_soul_jp`, which appends the JP-output
    instruction on top."""
    system = character.get("prompts", {}).get("soul_final_system", "")
    if not system:
        raise ValueError(
            "character.json tidak punya prompts.soul_final_system — "
            "cek struktur file-nya."
        )

    parts = [system]
    if memory_context:
        parts.append(f"[Memory Context]\n{memory_context}")
    if history_block:
        parts.append(f"[HISTORY]\n{history_block}")
    parts.append(f"[Chat]\n{username}: {current_message}")
    parts.append("[OUTPUT]")
    return "\n\n".join(parts)


def character_id(character: Dict) -> str:
    """The short id used for phrase_bank lookups etc (e.g. 'alfa')."""
    return character.get("id") or character.get("name", "default").lower()
