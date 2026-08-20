"""
tests/integration/test_full_generate_fixes.py

Verifies the three root-cause fixes made to
`legacy/neural_cloude/legacy_full_generate.py` after real-world testing
found: (1) chat history was never written, (2) tool-call observations
never reached the final generation prompt, (3) memory was never
persisted unless the model happened to call `save_user_note` itself.

The actual LLM calls (`run_turn`, `classify_client.complete`) are
mocked — this test is about the WIRING, not model quality, and must
run without a live LM Studio endpoint.
"""
import asyncio
import os
import shutil
import sys
import tempfile
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from core.legacy_bridge import import_legacy, import_legacy_sub, legacy_scope


def _make_fixtures(tmpdir):
    with legacy_scope():
        memory_mod = import_legacy("memory")
        chat_history_mod = import_legacy("chat_history")

    user_mem = memory_mod.UserMemory(user_id="u1", username="Shinri", storage_dir=tmpdir)
    chat_hist = chat_history_mod.ChatHistory("testchar", storage_dir=tmpdir)
    return user_mem, chat_hist


class _FakeState:
    def __init__(self):
        self.recent_observations = ["get_time_context: waktu=siang(12:03) hari=Wednesday"]


class _FakeReactLoop:
    def run(self, trigger, on_step=None):
        if on_step:
            on_step(1)


class _FakeAgent:
    def __init__(self, chat_hist):
        self.react = _FakeReactLoop()
        self.state = _FakeState()
        self.chat_hist = chat_hist


class _FakeClassifyClient:
    """Stubs the reflection pass's classify_client.complete() call."""
    def __init__(self, reply="Nama panggilan: Shinri-sensei"):
        self.reply = reply
        self.calls = []

    def complete(self, prompt, **kwargs):
        self.calls.append(prompt)
        return self.reply


def test_history_and_reflection_and_observations_wired():
    tmpdir = tempfile.mkdtemp()
    try:
        user_mem, chat_hist = _make_fixtures(tmpdir)
        agent = _FakeAgent(chat_hist)
        classify_client = _FakeClassifyClient()

        neural_cloude_lfg = import_legacy_sub("neural_cloude.legacy_full_generate")

        captured_calls = []
        real_builder = neural_cloude_lfg.build_context_and_directive

        def spy_builder(*args, **kwargs):
            captured_calls.append(kwargs)
            return real_builder(*args, **kwargs)

        async def fake_run_turn(classify_client_arg, streaming_client_arg, message,
                                 main_task_factory, speak, translate_one, caption_sink=None, **kwargs):
            await main_task_factory()  # exercises build_context() -> build_context_and_directive()
            await speak("Halo Shinri-sensei!", "akhir")  # jp/TTS side
            if caption_sink:
                await caption_sink("Halo Shinri-sensei!")  # ind/native side

        char_data = {"prompts": {"soul_final_system": "Kamu adalah karakter uji."}}

        with patch.object(neural_cloude_lfg, "run_turn", new=AsyncMock(side_effect=fake_run_turn)), \
             patch.object(neural_cloude_lfg, "build_context_and_directive", new=spy_builder):
            full_generate = neural_cloude_lfg.make_full_generate(
                agent, classify_client, streaming_client=object(),
            )
            segments, dominant = full_generate(
                "panggil aku shinri-sensei", user_mem,
                char_name="testchar", char_data=char_data, username="Shinri",
            )

        # 2a. Observations (tool-call results) actually reached the prompt builder.
        assert captured_calls, "build_context_and_directive() was never called"
        obs_block = captured_calls[0].get("observations_block", "")
        assert "12:03" in obs_block, f"tool observation missing from prompt: {obs_block!r}"

        # 1. History actually got written (was always empty before the fix).
        fresh_hist = chat_history_mod_get(tmpdir)
        msgs = fresh_hist.get_messages()
        roles = [m["role"] for m in msgs]
        assert "user" in roles and "assistant" in roles, f"chat history still empty: {msgs}"

        # 3. Reflection pass ran and persisted a fact via the SAME
        # classify_client the rest of the pipeline uses (no separate,
        # expensive dedicated model needed).
        assert classify_client.calls, "reflection pass never called classify_client.complete()"
        assert any("Shinri-sensei" in info for info in user_mem.data["info_user"]), \
            f"reflected fact was not persisted to user_mem: {user_mem.data['info_user']}"

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def chat_history_mod_get(tmpdir):
    with legacy_scope():
        chat_history_mod = import_legacy("chat_history")
    return chat_history_mod.ChatHistory("testchar", storage_dir=tmpdir)
