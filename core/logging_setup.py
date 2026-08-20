"""
core/logging_setup.py

Nothing in this codebase (old or new) ever wrote logs to disk — every
`[AGENT]`/`[MEMORY]`/`[CHAR]` line was `print()`-only and vanished the
moment the terminal closed. This sets up:

1. A `Tee` that mirrors stdout/stderr to a rotating file, so ALL output
   (including legacy's own print statements deep inside agent_core.py
   etc — those aren't touched/converted to `logging` calls, just
   captured as-is) ends up in `logs/nc_<date>.log` too.
2. Python's `logging` module, for structured entries from OUR OWN new
   code (cache hits/misses, character_memory writes, custom tool
   registration) — used via `logging.getLogger("nc")`.

Usage: call `setup_logging()` once, first thing, in app.py's main().
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime
from typing import TextIO

_LOG_DIR = "logs"


class _Tee:
    def __init__(self, *streams: TextIO):
        self._streams = streams

    def write(self, data: str) -> int:
        for s in self._streams:
            try:
                s.write(data)
                s.flush()  # crashes/kills shouldn't lose the last lines before the crash
            except Exception:
                pass
        return len(data)

    def flush(self) -> None:
        for s in self._streams:
            try:
                s.flush()
            except Exception:
                pass


def setup_logging(log_dir: str = _LOG_DIR) -> str:
    """Returns the path of the log file written this run."""
    os.makedirs(log_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(log_dir, f"nc_{ts}.log")
    log_file = open(log_path, "a", encoding="utf-8")

    sys.stdout = _Tee(sys.__stdout__, log_file)
    sys.stderr = _Tee(sys.__stderr__, log_file)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    logging.getLogger("nc").info("=== NC session started, logging to %s ===", log_path)
    return log_path
