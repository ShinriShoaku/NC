"""Replacement for the old `main.py`'s `build_opening_prompt()` /
`build_closing_prompt()` / `generate_from_prompt()` — generates event
greetings (opening/closing/thanks-for-gift) directly via neural_cloude's
`soul_generator`, with NO dependency on `main.py` at all.

Same return contract as the old functions:
`(responses: List[{"ind","jp","anim"}], dominant: str)` — drop-in for
`DesktopClient.opening()`/`.closing()` and `LiveServer`'s opening/closing/
thanks flows.

Language mode matches `legacy_full_generate.py`: by default this
generates in whatever language the persona's `soul_final_system` is
authored for (native_speaks_target_language=False — the common L2D
case, e.g. Indonesian with JP flavor words), and translates to JP for
the "jp" field (what actually goes to TTS). Forcing JP output directly
on top of an Indonesian-authored persona produces inconsistent output —
see `soul_generator.py`'s module docstring for the full explanation.
"""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

from .character_prompt import build_context_and_directive
from .soul_generator import generate_soul

DEFAULT_ANIM = "neutral"

OPENING_DIRECTIVE = (
    "[EVENT: STREAM DIMULAI] Stream baru saja mulai. Sapa penonton dengan "
    "hangat dan penuh semangat, perkenalkan dirimu secara singkat sesuai "
    "kepribadianmu. Ini bukan balasan ke pesan siapa pun — ini pembukaan stream."
)

CLOSING_DIRECTIVE = (
    "[EVENT: STREAM BERAKHIR] Stream akan segera berakhir. Ucapkan salam "
    "perpisahan yang hangat ke penonton, terima kasih sudah menonton, sesuai "
    "kepribadianmu. Ini bukan balasan ke pesan siapa pun — ini penutup stream."
)


def _seg(ind: str, jp: str, anim: str) -> Dict:
    return {"ind": ind, "jp": jp, "anim": anim}


async def _generate_event_async(
    streaming_client,
    character: Dict,
    directive: str,
    translate_one: Optional[Callable[[str], Awaitable[str]]],
    default_anim: str,
    native_speaks_target_language: bool,
) -> Tuple[List[Dict], str]:
    context = build_context_and_directive(
        character, current_message=directive, username="(system)",
    )
    responses: List[Dict] = []
    async for sentence in generate_soul(streaming_client, context):
        if native_speaks_target_language:
            # persona already speaks the TTS's target language directly
            responses.append(_seg(sentence, sentence, default_anim))
        else:
            jp = await translate_one(sentence) if translate_one else sentence
            responses.append(_seg(sentence, jp, default_anim))
    return responses, default_anim


def generate_from_directive(
    streaming_client,
    character: Dict,
    directive: str,
    translate_one: Optional[Callable[[str], Awaitable[str]]] = None,
    default_anim: str = DEFAULT_ANIM,
    native_speaks_target_language: bool = False,
) -> Tuple[List[Dict], str]:
    """Generic version — same machinery as generate_opening/closing/thanks
    but takes an arbitrary directive string. Use this for anything that
    used to go through the old main.py's `generate_from_prompt(prompt,
    char_data, ...)` with a custom prompt (e.g. tracker-built summaries,
    special announcements) — the old `LiveTracker.build_thanks_prompt()`
    output is still a plain string, just feed it in here directly."""
    return asyncio.run(
        _generate_event_async(
            streaming_client, character, directive, translate_one,
            default_anim, native_speaks_target_language,
        )
    )


def generate_opening(
    streaming_client,
    character: Dict,
    translate_one: Optional[Callable[[str], Awaitable[str]]] = None,
    default_anim: str = DEFAULT_ANIM,
    native_speaks_target_language: bool = False,
) -> Tuple[List[Dict], str]:
    """Sync wrapper — call from plain sync code (mirrors the old
    `generate_from_prompt(build_opening_prompt(...))`)."""
    return generate_from_directive(
        streaming_client, character, OPENING_DIRECTIVE, translate_one,
        default_anim, native_speaks_target_language,
    )


def generate_closing(
    streaming_client,
    character: Dict,
    translate_one: Optional[Callable[[str], Awaitable[str]]] = None,
    default_anim: str = DEFAULT_ANIM,
    native_speaks_target_language: bool = False,
) -> Tuple[List[Dict], str]:
    return generate_from_directive(
        streaming_client, character, CLOSING_DIRECTIVE, translate_one,
        default_anim, native_speaks_target_language,
    )


def generate_thanks(
    streaming_client,
    character: Dict,
    gift_name: str,
    username: str,
    translate_one: Optional[Callable[[str], Awaitable[str]]] = None,
    default_anim: str = DEFAULT_ANIM,
    native_speaks_target_language: bool = False,
) -> Tuple[List[Dict], str]:
    directive = (
        f'[EVENT: GIFT DITERIMA] {username} baru saja mengirim gift "{gift_name}". '
        f"Ucapkan terima kasih dengan hangat dan tulus sesuai kepribadianmu."
    )
    return generate_from_directive(
        streaming_client, character, directive, translate_one,
        default_anim, native_speaks_target_language,
    )
