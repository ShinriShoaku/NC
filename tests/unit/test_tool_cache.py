import os
import sys
import shutil
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from core.legacy_bridge import import_legacy_sub


def test_cache_miss_then_hit_with_normalization():
    tool_cache_mod = import_legacy_sub("neural_cloude.tool_cache")
    tmpdir = tempfile.mkdtemp()
    try:
        cache = tool_cache_mod.ToolCache("testchar", cache_dir=tmpdir)
        assert cache.get("cek jam sekarang") is None

        cache.put("cek jam sekarang", ["get_time_context: waktu=siang(12:03)"])

        # Case/punctuation-insensitive match.
        hit = cache.get("Cek jam sekarang?")
        assert hit == ["get_time_context: waktu=siang(12:03)"]
        assert cache.stats()["entries"] == 1
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_cache_persists_across_instances():
    tool_cache_mod = import_legacy_sub("neural_cloude.tool_cache")
    tmpdir = tempfile.mkdtemp()
    try:
        c1 = tool_cache_mod.ToolCache("testchar", cache_dir=tmpdir)
        c1.put("halo", ["some_tool: result"])

        c2 = tool_cache_mod.ToolCache("testchar", cache_dir=tmpdir)  # fresh instance, same file
        assert c2.get("halo") == ["some_tool: result"]
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_cache_expires_after_ttl():
    tool_cache_mod = import_legacy_sub("neural_cloude.tool_cache")
    tmpdir = tempfile.mkdtemp()
    try:
        cache = tool_cache_mod.ToolCache("testchar", cache_dir=tmpdir, ttl_s=0.01)
        cache.put("halo", ["x"])
        import time
        time.sleep(0.05)
        assert cache.get("halo") is None
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
