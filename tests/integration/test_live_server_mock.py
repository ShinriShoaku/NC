"""
tests/integration/test_live_server_mock.py

Runs the REAL `live/server.py` -> legacy `LiveServer` against an
in-process mock WebSocket relay (same protocol as
scripts/mock_tiktok_relay.py), verifying the event-routing side of
`--mode server` end-to-end: connect, receive JSON events, dispatch to
the right handler, update tracker/user state.

Deliberately does NOT send `#op`/`#end` — those trigger full LLM
generation (`_handle_opening`/`_handle_closing`), which needs a real
endpoint and would make this test slow/flaky without one. This test
covers the part that's actually verifiable in a sandbox: is the
WebSocket wiring and event dispatch correct. Chat-message generation
quality is already covered by test_full_generate_fixes.py (mocked LLM)
and needs a real endpoint for true end-to-end validation — see
docs/MIGRATION.md.
"""
import asyncio
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import pytest
import websockets

TEST_PORT = 18765  # unlikely to collide with a real relay on 5678


async def _mock_relay(events, ready_event, stop_event):
    async def handler(ws):
        ready_event.set()
        for delay, event in events:
            await asyncio.sleep(delay)
            await ws.send(json.dumps(event))
        while not stop_event.is_set():
            await asyncio.sleep(0.05)

    async with websockets.serve(handler, "localhost", TEST_PORT):
        while not stop_event.is_set():
            await asyncio.sleep(0.05)


def _run_relay_in_thread(events, ready_event, stop_event):
    asyncio.run(_mock_relay(events, ready_event, stop_event))


def test_live_server_receives_and_dispatches_events():
    from live.server import LiveServer

    events = [
        (0.1, {"type": "join", "user_id": "u1", "username": "Shinri"}),
        (0.1, {"type": "follow", "user_id": "u1", "username": "Shinri"}),
        (0.1, {"type": "like", "user_id": "u1", "username": "Shinri", "tap_count": 5}),
        (0.1, {"type": "share", "user_id": "u1", "username": "Shinri"}),
        (0.1, {"type": "gift", "user_id": "u1", "username": "Shinri", "gift_name": "Rose", "count": 2}),
    ]

    ready_event = threading.Event()
    stop_event = threading.Event()
    relay_thread = threading.Thread(
        target=_run_relay_in_thread, args=(events, ready_event, stop_event), daemon=True,
    )
    relay_thread.start()
    time.sleep(0.3)  # give the mock relay a moment to start listening

    server = LiveServer(ws_url=f"ws://localhost:{TEST_PORT}", character_name="alfa")

    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    # ready_event is set by the mock relay's handler once LiveServer
    # actually connects — confirms the ws wiring (host/port/URL) works.
    connected = ready_event.wait(timeout=10)
    assert connected, "LiveServer never connected to the mock relay — check ws wiring"

    # Wait for all scripted events to be sent + dispatched + tracked.
    time.sleep(2)

    summary = server.legacy.tracker.get_summary()
    assert summary["total_likes"] >= 5, f"like event doesn't seem to have reached the tracker: {summary}"
    assert summary["total_shares"] >= 1, f"share event doesn't seem to have reached the tracker: {summary}"

    stop_event.set()
