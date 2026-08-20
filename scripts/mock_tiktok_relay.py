#!/usr/bin/env python3
"""
scripts/mock_tiktok_relay.py

Standalone mock of the WebSocket relay app that `legacy/liveServer.py`
connects to (`ws_url`, default `ws://localhost:5678`). The real relay
app forwards TikTok Live events (comment/like/follow/gift/join/share)
as JSON text frames — this script does the same thing on a schedule,
so `--mode server` can be exercised without an actual TikTok stream.

Event schema (matches `LiveServer.dispatch()` in legacy/liveServer.py):
    {"type": "comment", "user_id": "u1", "username": "Shinri", "comment": "halo"}
    {"type": "like",    "user_id": "u1", "username": "Shinri", "tap_count": 5}
    {"type": "follow",  "user_id": "u1", "username": "Shinri"}
    {"type": "gift",    "user_id": "u1", "username": "Shinri", "gift_name": "Rose", "count": 1}
    {"type": "join",    "user_id": "u1", "username": "Shinri"}
    {"type": "share",   "user_id": "u1", "username": "Shinri"}
    {"type": "live_end"}

Usage:
    # Terminal 1:
    python3 scripts/mock_tiktok_relay.py

    # Terminal 2:
    python3 main.py --mode server --character alfa

Comments are BLOCKED by legacy's own `_on_comment` until `#op` is sent
first (matches real behavior — the streamer sends #op to start), so the
default script sends #op automatically after a short delay.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time

import websockets

DEFAULT_SCRIPT = [
    (1.0, {"type": "join", "user_id": "u1", "username": "Shinri"}),
    (1.0, {"type": "comment", "user_id": "admin", "username": "Shinri", "comment": "#op"}),
    (2.0, {"type": "follow", "user_id": "u1", "username": "Shinri"}),
    (1.0, {"type": "like", "user_id": "u1", "username": "Shinri", "tap_count": 5}),
    (1.5, {"type": "comment", "user_id": "u1", "username": "Shinri", "comment": "halo, apa kabar?"}),
    (3.0, {"type": "gift", "user_id": "u1", "username": "Shinri", "gift_name": "Rose", "count": 1}),
    (2.0, {"type": "share", "user_id": "u1", "username": "Shinri"}),
    (2.0, {"type": "comment", "user_id": "u1", "username": "Shinri", "comment": "#end"}),
]


async def _handler(ws, script):
    print(f"✅ [MOCK RELAY] Client connected: {ws.remote_address}")
    for delay, event in script:
        await asyncio.sleep(delay)
        payload = json.dumps(event)
        print(f"→ sending: {payload}")
        await ws.send(payload)
    print("[MOCK RELAY] Script finished — connection stays open, Ctrl+C to stop.")
    await ws.wait_closed()


async def main(host: str, port: int, script) -> None:
    print(f"[MOCK RELAY] Listening on ws://{host}:{port} — waiting for LiveServer to connect...")
    async with websockets.serve(lambda ws: _handler(ws, script), host, port):
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=5678)
    args = p.parse_args()
    try:
        asyncio.run(main(args.host, args.port, DEFAULT_SCRIPT))
    except KeyboardInterrupt:
        print("\n[MOCK RELAY] stopped.")
