"""Drop-in-compatible replacement for the old `main.full_generate()`,
built on `output_orchestrator.run_turn()`.

Matches the exact call contract `liveDesktop.py`'s `DesktopClient.chat()`
(and `liveServer.py`'s `ResponsePipeline`) use:

    full_generate(
        message, user_mem,
        char_name=..., char_data=..., username=...,
        stall_callback=..., segment_callback=...,
    ) -> (responses: List[Dict], dominant: str)

Each response/stall/segment dict has the same shape the old pipeline
used: {"ind": str, "jp": str, "anim": str} — so this can be swapped in
for `full_generate` in `liveDesktop.py`/`liveServer.py` without touching
`stall_callback`/`segment_callback`/`play_segments`/
`play_segments_streaming`, which already expect exactly this shape.

IMPORTANT — language mode: L2D-style `character.json` personas
(`soul_final_system`) are typically authored to speak their OWN natural
language (e.g. Indonesian with Japanese flavor interjections like
"ARA~"/"Fufu~"), with Japanese only needed separately for TTS. This
module generates in that native language and TRANSLATES to Japanese for
`speak()` (`speak_needs_translation=True` on `run_turn`) — NOT the
other way around. Forcing the model to answer directly in Japanese on
top of an Indonesian-authored persona produces inconsistent, sometimes
garbled output, since the model ends up fighting between "obey your
persona's authored voice" and "answer only in Japanese". See
`soul_generator.py`'s module docstring for the full explanation. If your
persona genuinely IS authored to speak Japanese directly, pass
`native_speaks_target_language=True` to skip translation.

IMPORTANT — mid_response thresholds: `agent_core.py`'s `ReActLoop`
routinely takes 2-3 steps for EVERY message (mood/expression/motion
selection is part of normal character behavior, not just "heavy work"
that needs a stall message) — `MAX_STEPS = 3`. Default thresholds here
are tuned to that: `mid_step_threshold` sits just above `MAX_STEPS` so
the routine 3-step mood-setting flow never triggers [response tengah],
and `mid_elapsed_threshold_s` is raised accordingly. Override these if
your `agent_core.py` fork has a different `MAX_STEPS`.

NOT yet implemented: dedicated anim-selection (the old pipeline's Pass
"anim", see config.py CALL_ROUTING, has no neural_cloude equivalent
yet) — every segment gets a fixed `default_anim` for now.
"""
from __future__ import annotations

import asyncio
from typing import Callable, Dict, List, Optional, Tuple

from .ack_manager import DEFAULT_BUDGET_S
from .agent_bridge import make_main_task_factory
from .character_prompt import build_context_and_directive, character_id
from .fast_classify import ToolTable
from .mid_response import StepReporter
from .output_orchestrator import run_turn
from .stream_translator import wrap_sync_translator

# Direct ID -> JP mapping for the exact stall/ack phrases defined in
# `phrase_bank.py`'s DEFAULT_BANK. Kept here (not in phrase_bank.py
# itself) since phrase_bank's return contract is ID-only and already
# depended on by tested code elsewhere — this is purely an adaptation
# for the "TTS needs JP" requirement of this specific bridge.
_ID_TO_JP_STALL: Dict[str, str] = {
    "Hmm, bentar ya, aku cek dulu.": "ちょっと待ってね、確認するから。",
    "Oke, tunggu sebentar.": "うん、ちょっと待ってね。",
    "Aku cariin dulu ya datanya.": "ちょっとデータ探すね。",
    "Ini agak butuh mikir nih, bentar ya.": "ちょっと考えるね、待ってて。",
    "Tunggu sebentar, aku proses dulu.": "ちょっと待ってね、今やってるから。",
    "Lagi aku kerjain, sabar ya.": "今頑張ってるから、もう少し待ってね。",
    "Aku dengerin kok, cerita aja.": "うん、聞いてるよ。話して。",
}

DEFAULT_ANIM = "neutral"

# agent_core.py's ReActLoop.MAX_STEPS is 3, and it ALWAYS takes 2-3 real
# LLM-call steps for routine mood/expression/motion selection — not just
# for "heavy" data lookups. Setting mid_step_threshold at MAX_STEPS + 1
# means the step-based trigger effectively never fires during normal
# character behavior, only for forks with a higher MAX_STEPS or repeated
# tool calls beyond the norm.
DEFAULT_MID_STEP_THRESHOLD = 4
DEFAULT_MID_ELAPSED_THRESHOLD_S = 8.0


def _seg(ind: str, jp: str, anim: str) -> Dict:
    return {"ind": ind, "jp": jp, "anim": anim}


def make_full_generate(
    agent,  # agent_core.StatefulAgent instance (has .react, .state, .user_mgr)
    classify_client,
    streaming_client,
    translate_one: Optional[Callable] = None,
    tool_table: Optional[ToolTable] = None,
    default_anim: str = DEFAULT_ANIM,
    ack_budget_s: float = DEFAULT_BUDGET_S,
    mid_step_threshold: int = DEFAULT_MID_STEP_THRESHOLD,
    mid_elapsed_threshold_s: float = DEFAULT_MID_ELAPSED_THRESHOLD_S,
    native_speaks_target_language: bool = False,
    generation_language_instruction: Optional[str] = None,
):
    """Builds a `full_generate`-compatible function bound to a specific
    `agent` (StatefulAgent) + LLM clients. `agent.react` is reused across
    calls exactly like the original — `ReActLoop` is a persistent object
    whose `.run()` gets invoked once per turn, not recreated each time.

    `native_speaks_target_language`: set True only if your persona is
    authored to output Japanese (or whatever `speak`/TTS needs) directly
    — skips the translate-for-TTS step. Default False matches the common
    L2D case (persona speaks its own natural language, e.g. Indonesian).
    """

    def full_generate(
        message: str,
        user_mem,
        char_name: str = "",
        char_data: Optional[Dict] = None,
        username: str = "",
        stall_callback: Optional[Callable[[Dict], None]] = None,
        segment_callback: Optional[Callable[[Dict], None]] = None,
    ) -> Tuple[List[Dict], str]:
        char_data = char_data or {}
        cid = character_id(char_data) if char_data else (char_name or "default").lower()

        collected: List[Dict] = []
        pending_captions: Dict[int, str] = {}
        caption_idx = {"i": 0}
        dominant_holder = {"anim": default_anim}

        async def _run() -> None:
            reporter = StepReporter()
            trigger = f"user={username} chat={message!r}"

            def build_context() -> str:
                memory_ctx = ""
                if user_mem is not None:
                    memory_ctx = "; ".join(user_mem.get_context_lines())
                return build_context_and_directive(
                    char_data,
                    current_message=message,
                    username=username,
                    memory_context=memory_ctx,
                )

            main_task_factory = make_main_task_factory(
                agent.react, trigger, build_context, reporter=reporter,
            )

            async def speak(text: str, stage: str) -> None:
                if stage in ("awal", "tengah"):
                    if stall_callback:
                        jp_text = _ID_TO_JP_STALL.get(text, text)
                        stall_callback(_seg(text, jp_text, dominant_holder["anim"]))
                    return
                # stage == "akhir": `text` here is ALREADY whatever
                # speak()/TTS needs (translated to JP when
                # native_speaks_target_language=False, which is the
                # common case — see run_turn's speak_needs_translation).
                #
                # Which branch (this one, or caption_sink below) arrives
                # first for a given index is NOT fixed — it depends on
                # which direction translation runs (translation adds
                # latency to whichever side needs it). `pending_captions`
                # + `caption_idx` together make the index-based pairing
                # symmetric: whichever side arrives first for index i
                # either fills in the other side immediately (if it's
                # already there) or leaves a placeholder for the other
                # side to pick up later.
                idx = len(collected)
                ind = pending_captions.pop(idx, "")
                seg = _seg(ind, text, dominant_holder["anim"])
                collected.append(seg)
                if segment_callback:
                    segment_callback(seg)

            async def caption_sink(caption_text: str) -> None:
                idx = caption_idx["i"]
                caption_idx["i"] += 1
                if idx < len(collected):
                    collected[idx]["ind"] = caption_text
                else:
                    pending_captions[idx] = caption_text

            _translate_one = translate_one or wrap_sync_translator(lambda t: t)

            await run_turn(
                classify_client,
                streaming_client,
                message,
                main_task_factory,
                speak,
                _translate_one,
                caption_sink=caption_sink,
                character_id=cid,
                tool_table=tool_table,
                reporter=reporter,
                ack_budget_s=ack_budget_s,
                mid_step_threshold=mid_step_threshold,
                mid_elapsed_threshold_s=mid_elapsed_threshold_s,
                speak_needs_translation=not native_speaks_target_language,
                generation_language_instruction=generation_language_instruction,
            )

        asyncio.run(_run())
        return collected, dominant_holder["anim"]

    return full_generate
