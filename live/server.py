"""
live/server.py
Facade over legacy `liveServer.LiveServer` — the full TikTok-live-connected
pipeline (chat/gift/follow/share event handling, batching, spam checks,
banter scheduling).

Unlike `liveDesktop.DesktopClient` (which needed live/desktop.py to do
the `full_generate` wiring itself — see that file's docstring),
`LiveServer.__init__` ALREADY calls `build_full_generate_for(...)` and
rebinds the module-global `full_generate` internally, so constructing
`LiveServer(...)` directly is correctly wired without extra steps here.

HONESTLY UNVERIFIED beyond "constructs and the same config/memory/main
namespace-collision fix applies here too" (see core/legacy_bridge.py) —
this needs a real TikTok live connection (via the companion relay app at
`ws_url`, not TikTok's API directly) to actually exercise, which isn't
available in a sandbox. `run()` itself is resilient to connection
failure (auto-reconnect with backoff), so it shouldn't crash even if
nothing is listening on `ws_url` — but "doesn't crash" isn't the same
as "verified working". Test this one yourself and report back.
"""
from __future__ import annotations

from typing import Optional

from core.legacy_bridge import import_legacy, legacy_scope


class LiveServer:
    def __init__(
        self,
        ws_url: Optional[str] = None,
        l2d_http: Optional[str] = None,
        l2d_ws: Optional[str] = None,
        character_name: Optional[str] = None,
    ) -> None:
        mod = import_legacy("liveServer")
        kwargs = {}
        if ws_url is not None:
            kwargs["ws_url"] = ws_url
        if l2d_http is not None:
            kwargs["l2d_http"] = l2d_http
        if l2d_ws is not None:
            kwargs["l2d_ws"] = l2d_ws
        if character_name is not None:
            kwargs["character_name"] = character_name
        with legacy_scope():
            self._impl = mod.LiveServer(**kwargs)

    def run(self) -> None:
        """Blocks until Ctrl+C — this is legacy's own asyncio.run() loop."""
        with legacy_scope():
            self._impl.run()

    @property
    def legacy(self):
        return self._impl
