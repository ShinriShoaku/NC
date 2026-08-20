"""
live/desktop.py
Facade over legacy `liveDesktop.DesktopClient` — the simplest working
end-to-end entry point (no TikTok live connection needed), good for
local testing of the whole pipeline via app.py.

IMPORTANT — mirrors a wiring step legacy does itself:
`liveDesktop.py` declares its own `full_generate = None` at module
level (see its comment: "dibangun di main(), setelah karakter dipilih").
It only gets bound to a real function inside `liveDesktop.py`'s own
interactive `main()`, via `build_full_generate_for(char_name, character,
...)`, which rebinds the module-global `full_generate` name.
`DesktopClient.chat()` looks that name up at CALL time, not import
time — so if we construct `DesktopClient` without first doing this
same wiring, `full_generate` is still `None` and calling `.chat()`
raises `TypeError: 'NoneType' object is not callable`.

This facade does that wiring itself (once) so callers don't need to
know legacy's module-global trick exists.
"""
from __future__ import annotations

from typing import Callable, Dict, Optional

from core.legacy_bridge import import_legacy, import_legacy_sub, legacy_scope
from output.presentation import from_legacy_segments
from core.result import PipelineResult


class DesktopClient:
    def __init__(
        self,
        user_id: str = "local",
        user_name: str = "Shinri",
        character_name: Optional[str] = None,
        character: Optional[Dict] = None,
        l2d=None,
        memory_dir: str = "memory",
        model_memory_dir: str = "memory",
    ) -> None:
        if not character_name or character is None:
            raise ValueError("character_name and character (character.json dict) are required")

        live_desktop_mod = import_legacy("liveDesktop")
        wiring = import_legacy_sub("neural_cloude.legacy_wiring")

        # Replicates liveDesktop.py's own main(): build full_generate for
        # this character, then bind it as liveDesktop's module-global
        # `full_generate` (that's literally the name DesktopClient.chat()
        # looks up internally).
        with legacy_scope():
            (full_generate, self._agent, self._model_mem, self._user_mgr,
             self._chat_hist, streaming_client, translate_one) = wiring.build_full_generate_for(
                character_name, character,
                memory_dir=memory_dir, model_memory_dir=model_memory_dir,
            )
        live_desktop_mod.full_generate = full_generate

        self._impl = live_desktop_mod.DesktopClient(
            user_id=user_id, user_name=user_name,
            character_name=character_name, character=character,
            l2d=l2d, streaming_client=streaming_client, translate_one=translate_one,
        )

    def chat(self, message: str, stall_callback: Optional[Callable] = None,
              segment_callback: Optional[Callable] = None) -> PipelineResult:
        with legacy_scope():
            segments, dominant = self._impl.chat(
                message, stall_callback=stall_callback, segment_callback=segment_callback,
            )
        return from_legacy_segments(segments, dominant)

    def opening(self) -> PipelineResult:
        with legacy_scope():
            segments, dominant = self._impl.opening()
        return from_legacy_segments(segments, dominant)

    def closing(self) -> PipelineResult:
        with legacy_scope():
            segments, dominant = self._impl.closing()
        return from_legacy_segments(segments, dominant)

    def speak(self, result: PipelineResult, l2d) -> None:
        """
        Actually plays a response through TTS + Live2D lipsync, using
        legacy's own `liveDesktop.play_segments()` (fetch TTS, prefetch
        next segment while playing current, sync mouth via `l2d`).
        `l2d` is the RAW legacy Live2DClient (see live/live2d.py's
        `.legacy` property), not our facade — play_segments expects it
        directly. No-op if `l2d` is None (text-only mode).
        """
        if l2d is None or not result.raw:
            return
        live_desktop_mod = import_legacy("liveDesktop")
        with legacy_scope():
            live_desktop_mod.play_segments(result.raw, result.dominant_emotion, l2d)

    @property
    def user_mem(self):
        """Legacy UserMemory object for this session's user — read-only peek, for logging."""
        return self._impl.user_mem
