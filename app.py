"""
app.py — Application composition root.

This is where every domain gets wired together. Nothing here contains
business logic (that all lives in character/, memory/, output/, live/)
— this file only constructs objects and hands them to each other.

Desktop mode by default now ALSO connects Live2D + checks the TTS
server, exactly like legacy `liveDesktop.py`'s own interactive `main()`
did — use --no-voice to fall back to text-only.
"""
from __future__ import annotations

import argparse
import sys

from character.manager import CharacterManager
from core.logging_setup import setup_logging


def _print_memory_snapshot(user_mem, label: str) -> None:
    """
    Makes memory actually visible during testing (this was invisible
    before — you had no way to tell if `full_generate`'s ReAct mutate()
    calls were actually persisting anything to memory/*.json).
    """
    lines = user_mem.get_context_lines()
    print(f"[MEMORY:{label}] file={user_mem.filepath}")
    if lines:
        for line in lines:
            print(f"[MEMORY:{label}]   {line}")
    else:
        print(f"[MEMORY:{label}]   (kosong)")
    print(f"[MEMORY:{label}]   romance_points={user_mem.romance_points}")


def run_desktop(character_id: str = None, user_id: str = "local", user_name: str = "Shinri",
                 use_voice: bool = True) -> None:
    from config.settings import load_settings
    from live.desktop import DesktopClient

    settings = load_settings()
    char_mgr = CharacterManager()
    active_id = character_id or char_mgr.active_id or (char_mgr.list_ids()[0] if char_mgr.list_ids() else "default")
    char_data = char_mgr.load(active_id)

    l2d = None
    if use_voice:
        import requests
        from live.live2d import Live2D
        print("[NC] Connecting Live2D (ws://localhost:9001)...")
        l2d = Live2D()
        l2d.add_listener(lambda t, _: print("[L2D] lipSync selesai") if t == "lipSyncFinished" else None)
        print("[NC] Checking TTS server (http://localhost:7861)...")
        try:
            requests.get("http://localhost:7861/docs", timeout=2)
            print("[NC] TTS server OK")
        except Exception:
            print("[NC] WARNING: TTS server tidak merespons — text tetap jalan, suara/lipsync tidak akan main.")

    client = DesktopClient(
        user_id=user_id, user_name=user_name,
        character_name=active_id, character=char_data,
        l2d=(l2d.legacy if l2d else None),
        memory_dir=settings.memory_dir,
        model_memory_dir=settings.model_memory_dir,
    )

    print(f"\n[NC] Desktop mode — character: {active_id}. Ctrl+C to quit.")
    print(f"[NC] Voice/Live2D: {'ON' if l2d else 'OFF (--no-voice)'}")
    print("[NC] [AGENT] lines below ARE the tool-call log (set_expression/play_motion/etc — from legacy's own ReAct loop).")
    print("[NC] [MEMORY] lines show what's actually stored per turn.\n")

    _print_memory_snapshot(client.user_mem, "before")
    try:
        while True:
            msg = input("\nYou: ").strip()
            if not msg:
                continue
            result = client.chat(msg)
            for cmd in result.commands:
                print(f"[{result.dominant_emotion}] {cmd.text}")
            _print_memory_snapshot(client.user_mem, "after")
            if l2d:
                client.speak(result, l2d.legacy)
    except (KeyboardInterrupt, EOFError):
        print("\n[NC] bye.")


def run_server(character_name: str = None) -> None:
    from live.server import LiveServer
    print("[NC] Server mode — connecting to TikTok live relay + Live2D...")
    print("[NC] Kirim #op di chat TikTok untuk OPENING, #end untuk CLOSING.")
    server = LiveServer(character_name=character_name)
    server.run()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="NC — new architecture bootstrap")
    parser.add_argument("--mode", choices=["desktop", "server"], default="desktop")
    parser.add_argument("--character", default=None, help="character id, e.g. kasumi (default: last active)")
    parser.add_argument("--user-id", default="local")
    parser.add_argument("--user-name", default="Shinri")
    parser.add_argument("--no-voice", action="store_true", help="skip Live2D + TTS, text-only")
    parser.add_argument("--no-log-file", action="store_true", help="skip writing logs/nc_*.log")
    args = parser.parse_args(argv)

    if not args.no_log_file:
        log_path = setup_logging()
        print(f"[NC] Logging to {log_path}")

    if args.mode == "desktop":
        run_desktop(character_id=args.character, user_id=args.user_id, user_name=args.user_name,
                    use_voice=not args.no_voice)
    else:
        run_server(character_name=args.character)


if __name__ == "__main__":
    main(sys.argv[1:])
