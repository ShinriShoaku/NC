"""
tests/integration/test_wiring_extras.py
Verifies: (1) custom tools from mcp_custom_tools.json get registered
into the ACTIVE agent_core.ToolRegistry (previously silently
unreachable — they were only ever wired into the old, unused main.py
pipeline), and (2) character_memory read/write is actually connected.
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from core.legacy_bridge import import_legacy, import_legacy_sub, legacy_scope


def test_custom_tools_registered_into_active_registry():
    with legacy_scope():
        wiring = import_legacy_sub("neural_cloude.legacy_wiring")

    tmpdir = tempfile.mkdtemp()
    try:
        char_data = {"name": "testchar", "prompts": {"soul_final_system": "uji"}, "animations": []}
        with legacy_scope():
            (full_generate, agent, model_mem, user_mgr, chat_hist, sc, to) = wiring.build_full_generate_for(
                "testchar", char_data, memory_dir=tmpdir, model_memory_dir=tmpdir, chat_hist_dir=tmpdir,
            )
        # mcp_custom_tools.json ships with one example tool by default.
        tool = agent.registry.get("example_http_tool")
        assert tool is not None, "custom tool from mcp_custom_tools.json was not registered"
        assert "query" in tool.args_schema
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_character_memory_write_increments_interaction_count():
    with legacy_scope():
        character_memory_mod = import_legacy("character_memory")

    tmpdir = tempfile.mkdtemp()
    try:
        char_data = {"name": "testchar"}
        with legacy_scope():
            cm = character_memory_mod.load("testchar", char_data, char_dir=tmpdir)
        assert cm.get_field("interaction_count") is None

        cm.set_field("interaction_count", "1")
        with legacy_scope():
            character_memory_mod.save(cm, char_dir=tmpdir)

        with legacy_scope():
            cm2 = character_memory_mod.load("testchar", char_data, char_dir=tmpdir)
        assert cm2.get_field("interaction_count") == "1", \
            "character_memory write didn't persist — .bin wiring broken"
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
