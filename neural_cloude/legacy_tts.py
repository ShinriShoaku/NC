"""HTTP TTS client compatible with the old `liveDesktop.py`'s
`request_tts()` contract:

    POST {server_url} {"text": jp_text, "model": model, **params}
    -> {"path": "/local/path/to/output.wav"}

The server itself is your own hosted TTS service — not vendored here,
just this client side, so this only needs the endpoint URL/params, not
server code. `wav_path` returned must be readable on the SAME
filesystem this process runs on (matches the original assumption in
liveDesktop.py, where the TTS server and the desktop client run on the
same machine or share a mount).

The server reuses ONE output path per call (e.g. always `kokoro.wav`) —
`tts_to_tempfile()` mirrors the old `_tts_to_tempfile()` copy-safety
logic: copies to a unique temp file immediately, so a concurrent/
prefetched request doesn't overwrite the file mid-playback.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Optional

DEFAULT_TTS_PARAMS = {
    "language": "Japanese",
    "noise_scale": 0.6,
    "noise_scale_w": 0.8,
    "length_scale": 1.2,
    "is_symbol": False,
}


def request_tts_sync(
    jp_text: str,
    server_url: str = "http://localhost:7861/api/tts_fast",
    model: str = "kokoro",
    params: Optional[dict] = None,
    timeout: float = 30.0,
) -> Optional[str]:
    """Blocking HTTP call — same contract as the old `request_tts()`.
    Run this via `asyncio.to_thread` when calling from async code (which
    `live2d_speak_adapter.make_speak_fn` already does automatically for
    any plain sync `synthesize` callable — see its docstring)."""
    import httpx

    payload = {"text": jp_text, "model": model, **(params or DEFAULT_TTS_PARAMS)}
    try:
        resp = httpx.post(server_url, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        path = data.get("path")
        if not path:
            return None
        if not os.path.exists(path):
            return None
        return path
    except Exception:
        return None


def tts_to_tempfile(
    jp_text: str,
    server_url: str = "http://localhost:7861/api/tts_fast",
    model: str = "kokoro",
    params: Optional[dict] = None,
    timeout: float = 30.0,
) -> Optional[str]:
    """Fetch + copy to a unique temp file, mirroring the old
    `_tts_to_tempfile()`. Use this (not `request_tts_sync` directly) as
    the `synthesize` callable passed to `make_speak_fn` if you have
    concurrent/prefetch scenarios, same as the original pipeline did."""
    src = request_tts_sync(jp_text, server_url=server_url, model=model, params=params, timeout=timeout)
    if not src or not os.path.exists(src):
        return None
    try:
        tmp_dir = os.path.dirname(src)
        fd, dst = tempfile.mkstemp(suffix=".wav", dir=tmp_dir)
        os.close(fd)
        shutil.copy2(src, dst)
        return dst
    except Exception:
        return src  # fallback: use src directly (unsafe under concurrency, but not empty-handed)


def make_synthesize_fn(
    server_url: str = "http://localhost:7861/api/tts_fast",
    model: str = "kokoro",
    params: Optional[dict] = None,
    use_tempfile_copy: bool = True,
):
    """Returns a sync `synthesize(jp_text) -> wav_path` callable ready to
    pass into `neural_cloude.live2d_speak_adapter.make_speak_fn`. Kept
    sync deliberately — `make_speak_fn` offloads sync callables to a
    worker thread automatically, so this never blocks the event loop."""

    def synthesize(jp_text: str) -> Optional[str]:
        if use_tempfile_copy:
            return tts_to_tempfile(jp_text, server_url=server_url, model=model, params=params)
        return request_tts_sync(jp_text, server_url=server_url, model=model, params=params)

    return synthesize
