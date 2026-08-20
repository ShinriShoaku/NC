"""Adapts the old `wav_detector.WavVoiceDetector` + a Live2D client (the
old `live2d_client.Live2DClient`, or any duck-typed equivalent with a
`start_lipsync(model_id, model_map, text, total_duration_ms)` method)
into a `SpeakFn` compatible with `output_orchestrator.run_turn`.

TTS synthesis itself (JP text -> WAV file) is NOT included here — that's
whatever engine the old pipeline already used, injected as `synthesize`.
This module's job is only the plumbing after synthesis: lipsync mapping
+ dispatch + honoring playback duration, so `speak()` only resolves once
the utterance has actually finished — which is exactly what
`output_orchestrator` relies on for its non-overlap guarantee.
"""
from __future__ import annotations

import asyncio
import inspect
from typing import Awaitable, Callable, Protocol, Union

from .wav_detector import WavVoiceDetector

SynthesizeFn = Callable[[str], Union[str, Awaitable[str]]]  # jp_text -> wav_path


class Live2DLipsyncClient(Protocol):
    def start_lipsync(
        self, model_id: int, model_map: int, text: str, total_duration: int
    ) -> str:
        ...


def make_speak_fn(
    live2d_client: Live2DLipsyncClient,
    synthesize: SynthesizeFn,
    model_id: int = 0,
    model_map: int = 0,
    min_playback_s: float = 0.0,
) -> Callable[[str, str], Awaitable[None]]:
    """Returns an async `speak(text, stage)` for `output_orchestrator.run_turn`.

    `synthesize` may be sync or async, and must return a WAV file path.
    Blocking calls (synthesis if sync, wav analysis, the live2d HTTP
    call) are all offloaded via `asyncio.to_thread` so none of them
    stall the event loop — which matters here more than usual since
    [awal]/[tengah] utterances need to keep flowing while the ReAct loop
    (also on its own thread, see `agent_bridge.py`) keeps working.
    """

    async def speak(text: str, stage: str) -> None:
        if inspect.iscoroutinefunction(synthesize):
            wav_path = await synthesize(text)
        else:
            # Plain sync callable (e.g. a blocking HTTP call to a TTS
            # server) — MUST run in a worker thread, not called directly
            # here, or it freezes the event loop for however long the
            # call takes (real TTS servers can take seconds).
            wav_path = await asyncio.to_thread(synthesize, text)

        analysis = await asyncio.to_thread(WavVoiceDetector.analyze, wav_path, text)
        mapped = analysis.get("mappedOutput", "")
        duration_ms = analysis.get("wavDurationMs", 0) or 0

        await asyncio.to_thread(
            live2d_client.start_lipsync, model_id, model_map, mapped, duration_ms
        )

        wait_s = max(duration_ms / 1000, min_playback_s)
        if wait_s > 0:
            await asyncio.sleep(wait_s)

    return speak
