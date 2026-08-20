"""
tests/unit/test_legacy_namespace_collision.py

Regression test for a real bug found while testing this against a live
LM Studio setup: our new `config/` and `memory/` packages have the same
bare import name as legacy's `config.py` and `memory.py`. Python's
sys.modules cache is global-per-name, so whichever side got imported
first used to "win" the name for the rest of the process, breaking the
other side (`AttributeError: module 'config' has no attribute
'STORAGE_DIR'` when our package shadowed legacy's, or the reverse).

This test reproduces the exact failure sequence that surfaced it: our
own `config.settings` gets imported BEFORE anything touches legacy —
then legacy is loaded — then our own package is used again. All three
steps must keep working.
"""
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


def test_own_config_package_unaffected_by_legacy_loading():
    # Reset any cached state from other tests in this same session.
    for name in ("config", "memory"):
        sys.modules.pop(name, None)

    from config.settings import load_settings
    settings_before = load_settings()
    assert settings_before.memory_dir  # our package resolved correctly

    # Now force a legacy module graph load (this used to poison sys.modules).
    from core.legacy_bridge import import_legacy
    import_legacy("character_manager")

    # Our own package must still resolve correctly afterward.
    settings_after = load_settings()
    assert settings_after.memory_dir == settings_before.memory_dir


def test_legacy_config_resolves_correctly_even_after_our_package_is_cached():
    # Poison sys.modules['config'] with OUR package first (this is what
    # broke it originally).
    import config.settings  # noqa: forces our package into sys.modules['config']

    from core.legacy_bridge import get_legacy_pipeline
    legacy = get_legacy_pipeline()
    # If the collision weren't fixed, attribute access inside legacy's
    # own modules (which do `import config; config.STORAGE_DIR`) would
    # have failed at import time already, and get_legacy_pipeline()
    # would have raised. Reaching this line at all is the assertion.
    assert hasattr(legacy, "full_generate")
