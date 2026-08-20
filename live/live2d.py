"""
live/live2d.py — Live2D boundary (section 19).
Facade over legacy `live2d_client.Live2DClient` (websocket to the L2D
frontend). Chat responses are NOT sent through this facade directly —
legacy's own `liveDesktop.play_segments(segments, expression, l2d)`
already handles TTS-fetch + prefetch + lipsync + Live2D display
together (see live/desktop.py's `speak()`); this facade just owns
constructing/connecting the client and simple one-off actions.
"""
from __future__ import annotations

from typing import Callable

from core.legacy_bridge import import_legacy


class Live2D:
    def __init__(self, base_url: str = "http://localhost:9000", ws_url: str = "ws://localhost:9001") -> None:
        mod = import_legacy("live2d_client")
        self._impl = mod.Live2DClient(base_url=base_url, ws_url=ws_url)

    def random_tap_all(self) -> None:
        self._impl.random_tap_all()

    def add_listener(self, callback: Callable) -> None:
        self._impl.add_listener(callback)

    def remove_listener(self, callback: Callable) -> None:
        self._impl.remove_listener(callback)

    @property
    def legacy(self):
        """Raw legacy client — needed by liveDesktop.play_segments(), which expects it directly."""
        return self._impl
