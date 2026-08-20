"""output_orchestrator.py — sequences [response awal] -> [response tengah]
-> [response akhir] sentences onto a single "speak" channel, so
audio/animation playback never overlaps, while captions run on their own
non-blocking branch.

This module owns SEQUENCING only — it doesn't know how audio actually
gets played. That's the injected `speak` callable's job (wire it to the
real TTS/live2d dispatch queue later). As long as `speak(text, stage)`
only resolves once that utterance has actually finished playing (or is
fully queued for strictly sequential playback downstream), this module
guarantees [awal] -> [tengah] -> each sentence never overlap.

Flow per turn:
  1. Fast-classify + ack decision (`ack_manager.decide_ack`) runs first.
  2. `main_task_factory()` — the heavy background work (tool execution /
     context assembly) — starts immediately as its own asyncio.Task, so
     it progresses WHILE [awal] is being spoken, not after.
  3. If [awal] fired, `speak(ack.text, "awal")` is awaited.
  4. If the main task is still running, `watch_mid_response` races it
     against step/elapsed thresholds; if one fires, `speak(mid.text,
     "tengah")` is awaited.
  5. Once the main task resolves (to `context_and_directive`),
     `generate_soul` streams sentences in the persona's native voice
     language, teed into two branches. Which branch gets translated
     depends on `speak_needs_translation`:

     - `speak_needs_translation=False` (default — persona speaks the
       TTS's target language directly, e.g. a persona authored to speak
       Japanese): the TTS branch speaks sentences AS GENERATED (fastest
       path), the caption branch translates for on-screen display —
       matches the original neural_cloude design.
     - `speak_needs_translation=True` (persona speaks its own natural
       language — e.g. Indonesian with JP flavor words — and TTS needs a
       DIFFERENT language, e.g. full Japanese): the TTS branch
       translates each sentence before speaking (adds one translation
       call to the critical path, same as this needing to happen
       somewhere), while the caption branch gets the RAW generated text
       directly, with ZERO extra LLM calls (it's already in the right
       language for on-screen captions). See `soul_generator`'s module
       docstring for how to tell which mode your persona needs.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Awaitable, Callable, List, Optional

from .ack_manager import AckDecision, decide_ack
from .fast_classify import ToolTable
from .llm_client import LLMClient
from .mid_response import MidResponseDecision, StepReporter, watch_mid_response
from .soul_generator import StreamingLLMClient, generate_soul
from .stream_translator import tee, translate_stream

SpeakFn = Callable[[str, str], Awaitable[None]]  # (text, stage) -> None
TranslateFn = Callable[[str], Awaitable[str]]  # (text) -> translated_text
CaptionFn = Callable[[str], Awaitable[None]]  # (caption_text) -> None


@dataclass
class TurnResult:
    ack: Optional[AckDecision]
    mid: Optional[MidResponseDecision]
    jp_sentences: List[str] = field(default_factory=list)  # what got spoken (post-translation if applicable)
    id_captions: List[str] = field(default_factory=list)  # what got captioned


async def run_turn(
    classify_client: LLMClient,
    streaming_client: StreamingLLMClient,
    message: str,
    main_task_factory: Callable[[], Awaitable[str]],
    speak: SpeakFn,
    translate_one: TranslateFn,
    caption_sink: Optional[CaptionFn] = None,
    character_id: str = "default",
    tool_table: Optional[ToolTable] = None,
    reporter: Optional[StepReporter] = None,
    ack_budget_s: float = 5.0,
    mid_elapsed_threshold_s: float = 4.0,
    mid_step_threshold: int = 2,
    speak_needs_translation: bool = False,
    generation_language_instruction: Optional[str] = None,
) -> TurnResult:
    """Run one full user turn end to end.

    `main_task_factory` produces the heavy background work (tool
    execution / context assembly) and must resolve to the
    `context_and_directive` string `generate_soul` needs. For turns that
    don't need any heavy work (e.g. chitchat), pass a factory that
    resolves near-instantly — [tengah] naturally never fires in that
    case since the main task finishes before any threshold is crossed.

    `speak_needs_translation`: see module docstring. `translate_one`'s
    direction depends on this flag — when True, it must convert FROM the
    persona's native generation language TO whatever `speak`/TTS needs;
    when False (default), it converts FROM the generated (TTS) language
    TO whatever captions should display in.
    """
    ack = decide_ack(
        classify_client,
        message,
        character_id=character_id,
        tool_table=tool_table,
        budget_s=ack_budget_s,
    )

    # Start the heavy work immediately — it progresses in the background
    # while [awal] (and possibly [tengah]) are being spoken.
    main_task: "asyncio.Task[str]" = asyncio.create_task(main_task_factory())

    mid: Optional[MidResponseDecision] = None

    if ack.should_ack and ack.text:
        await speak(ack.text, "awal")

    if not main_task.done():
        mid = await watch_mid_response(
            main_task,
            character_id=character_id,
            reporter=reporter,
            step_threshold=mid_step_threshold,
            elapsed_threshold_s=mid_elapsed_threshold_s,
        )
        if mid.fired and mid.text:
            await speak(mid.text, "tengah")

    context_and_directive = await main_task

    jp_sentences: List[str] = []
    id_captions: List[str] = []

    soul_stream = generate_soul(
        streaming_client, context_and_directive,
        language_instruction=generation_language_instruction,
    )
    tts_branch, caption_branch = await tee(soul_stream, n=2)

    if speak_needs_translation:
        async def drain_tts() -> None:
            async for translated in translate_stream(tts_branch, translate_one):
                jp_sentences.append(translated)
                await speak(translated, "akhir")

        async def drain_captions() -> None:
            async for native_text in caption_branch:
                id_captions.append(native_text)
                if caption_sink is not None:
                    await caption_sink(native_text)
    else:
        async def drain_tts() -> None:
            async for sentence in tts_branch:
                jp_sentences.append(sentence)
                await speak(sentence, "akhir")

        async def drain_captions() -> None:
            async for id_text in translate_stream(caption_branch, translate_one):
                id_captions.append(id_text)
                if caption_sink is not None:
                    await caption_sink(id_text)

    await asyncio.gather(drain_tts(), drain_captions())

    return TurnResult(ack=ack, mid=mid, jp_sentences=jp_sentences, id_captions=id_captions)
