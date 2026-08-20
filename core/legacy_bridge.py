"""
core/legacy_bridge.py
======================
The ONLY module in the new architecture allowed to reach into `legacy/`.

Per section 21 "Legacy Migration" of NC_ARCHITECTURE_REDESIGN.md, legacy
code is not deleted overnight. It is wrapped by an adapter, used by the
new implementation, covered by tests, then retired — one function at a
time (see docs/MIGRATION.md for the current status per domain).

Every other new module (ai/, character/, memory/, tools/, agent/,
banter/, output/, live/) must go through the facades in those packages
instead of importing `legacy` directly. This keeps the "dilarang
`from main import ...` di module production" rule (section 5.2) honest:
that rule is about *scattering* legacy imports everywhere, not about
never reusing proven code. There is exactly one door, and this is it.
"""
from __future__ import annotations

import contextlib
import importlib
import os
import sys
import threading
from typing import Any

_LOCK = threading.Lock()
_LEGACY_MAIN = None

_LEGACY_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "legacy"))

# ---------------------------------------------------------------------------
# NAME COLLISION NOTE
# ---------------------------------------------------------------------------
# Three names collide between our new architecture and legacy's flat
# modules: `config/` (vs legacy `config.py`), `memory/` (vs legacy
# `memory.py`), and our root `main.py` bootstrap (vs legacy `main.py`).
# Python's sys.modules cache is a single global namespace keyed by bare
# name — whichever one gets imported first "wins" that slot for the rest
# of the process, silently breaking the other side (e.g.
# `AttributeError: module 'config' has no attribute 'STORAGE_DIR'`, or
# `get_legacy_pipeline()` returning our 5-line bootstrap instead of
# legacy's 3000-line main.py). This got worse under pytest specifically,
# where many test files each do their own `sys.path.insert(0, ...)`
# during collection, so plain sys.path search order can't be trusted.
#
# Fix: legacy modules are always loaded inside `_legacy_namespace()`,
# which (a) forces `legacy/` to the very front of sys.path and (b)
# temporarily clears these three bare names from sys.modules so a fresh
# search is forced to find legacy's files, then restores whatever was
# cached before on exit — so our own `config/`, `memory/` and `main.py`
# resolve normally everywhere else.
# ---------------------------------------------------------------------------
_COLLIDING_NAMES = ("config", "memory", "main")


def legacy_dir() -> str:
    return _LEGACY_DIR


def ensure_on_path() -> None:
    """
    Legacy modules use flat, non-package imports internally
    (`import config`, `from memory import UserMemoryManager`,
    `import main as _main`, ...). Rather than editing 30+ files and
    risking behavior drift, legacy/ is made importable as a flat
    namespace — exactly how it ran before migration started.

    Always moved to the very front of sys.path (not just inserted if
    absent) so nothing that got prepended later — e.g. pytest's own
    per-test-file `sys.path.insert(0, ...)` during collection — can end
    up searched before it.
    """
    if _LEGACY_DIR in sys.path:
        sys.path.remove(_LEGACY_DIR)
    sys.path.insert(0, _LEGACY_DIR)


@contextlib.contextmanager
def _legacy_namespace():
    """See NAME COLLISION NOTE above."""
    ensure_on_path()
    saved = {name: sys.modules.get(name) for name in _COLLIDING_NAMES}
    for name in _COLLIDING_NAMES:
        sys.modules.pop(name, None)
    try:
        yield
    finally:
        for name in _COLLIDING_NAMES:
            sys.modules.pop(name, None)
            if saved[name] is not None:
                sys.modules[name] = saved[name]
            # else: leave unset so our own config/ or memory/ package
            # resolves fresh, normally, the next time it's imported.


def legacy_scope():
    """
    Public version of `_legacy_namespace()`. A handful of legacy
    functions do `import config` / `import memory` INSIDE a function
    body (deferred, at call time, not at module-load time) —
    `character_memory.py`, `agent_core.py`, `main.py`, and
    `neural_cloude/legacy_wiring.py` all do this at least once. Any
    facade that CALLS one of those functions (not just imports the
    module) must wrap the call:

        with legacy_scope():
            self._impl.some_method(...)

    so that deferred `import config`/`import memory` resolve to legacy's
    files even if our own config/ or memory/ package happened to already
    be cached under those bare names from earlier in the same process.
    """
    return _legacy_namespace()


def get_legacy_pipeline() -> Any:
    """
    Returns the legacy `main` module.

    Safe to import: main.py's CLI loop only runs behind
    `if __name__ == "__main__":`, so importing it just defines
    functions/classes (full_generate, _llm_call, _category_classify,
    CHARACTER, etc.) without starting anything.
    """
    global _LEGACY_MAIN
    with _LOCK:
        if _LEGACY_MAIN is None:
            with _legacy_namespace():
                import main as _legacy_main  # noqa: intentional flat import
            _LEGACY_MAIN = _legacy_main
    return _LEGACY_MAIN


def import_legacy(module_name: str) -> Any:
    """Import any other flat legacy module by name (e.g. 'banter_manager')."""
    with _legacy_namespace():
        return importlib.import_module(module_name)


def import_legacy_sub(module_path: str) -> Any:
    """Import a module from the legacy `neural_cloude` sub-package, e.g. 'neural_cloude.stream_translator'."""
    with _legacy_namespace():
        return importlib.import_module(module_path)
