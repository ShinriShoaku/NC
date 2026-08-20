"""Drop-in-compatible replacement for the old `main.full_generate()`,
built on `output_orchestrator.run_turn()`.

Matches the exact call contract `liveDesktop.py`'s `DesktopClient.chat()`
(and `liveServer.py`'s `ResponsePipeline`) use:

    full_generate(
        message, user_mem,
        char_name=..., char_data=..., username=...,
        stall_callback=..., segment_callback=...,
    ) -> (responses: List[Dict], dominant: str)

Each response/stall/segment dict has the same shape the old pipeline
used: {"ind": str, "jp": str, "anim": str} — so this can be swapped in
for `full_generate` in `liveDesktop.py`/`liveServer.py` without touching
`stall_callback`/`segment_callback`/`play_segments`/
`play_segments_streaming`, which already expect exactly this shape.

IMPORTANT — language mode: L2D-style `character.json` personas
(`soul_final_system`) are typically authored to speak their OWN natural
language (e.g. Indonesian with Japanese flavor interjections like
"ARA~"/"Fufu~"), with Japanese only needed separately for TTS. This
module generates in that native language and TRANSLATES to Japanese for
`speak()` (`speak_needs_translation=True` on `run_turn`) — NOT the
other way around. Forcing the model to answer directly in Japanese on
top of an Indonesian-authored persona produces inconsistent, sometimes
garbled output, since the model ends up fighting between "obey your
persona's authored voice" and "answer only in Japanese". See
`soul_generator.py`'s module docstring for the full explanation. If your
persona genuinely IS authored to speak Japanese directly, pass
`native_speaks_target_language=True` to skip translation.

IMPORTANT — mid_response thresholds: `agent_core.py`'s `ReActLoop`
routinely takes 2-3 steps for EVERY message (mood/expression/motion
selection is part of normal character behavior, not just "heavy work"
that needs a stall message) — `MAX_STEPS = 3`. Default thresholds here
are tuned to that: `mid_step_threshold` sits just above `MAX_STEPS` so
the routine 3-step mood-setting flow never triggers [response tengah],
and `mid_elapsed_threshold_s` is raised accordingly. Override these if
your `agent_core.py` fork has a different `MAX_STEPS`.

NOT yet implemented: dedicated anim-selection (the old pipeline's Pass
"anim", see config.py CALL_ROUTING, has no neural_cloude equivalent
yet) — every segment gets a fixed `default_anim` for now.
"""
from __future__ import annotations

import asyncio
from typing import Callable, Dict, List, Optional, Tuple

from .ack_manager import DEFAULT_BUDGET_S
from .agent_bridge import run_react_and_build_context
from .character_prompt import build_context_and_directive, character_id
from .fast_classify import ToolTable
from .mid_response import StepReporter
from .output_orchestrator import run_turn
from .stream_translator import wrap_sync_translator
from .tool_cache import ToolCache

# Direct ID -> JP mapping for the exact stall/ack phrases defined in
# `phrase_bank.py`'s DEFAULT_BANK. Kept here (not in phrase_bank.py
# itself) since phrase_bank's return contract is ID-only and already
# depended on by tested code elsewhere — this is purely an adaptation
# for the "TTS needs JP" requirement of this specific bridge.
_ID_TO_JP_STALL: Dict[str, str] = {
    "Hmm, bentar ya, aku cek dulu.": "ちょっと待ってね、確認するから。",
    "Oke, tunggu sebentar.": "うん、ちょっと待ってね。",
    "Aku cariin dulu ya datanya.": "ちょっとデータ探すね。",
    "Ini agak butuh mikir nih, bentar ya.": "ちょっと考えるね、待ってて。",
    "Tunggu sebentar, aku proses dulu.": "ちょっと待ってね、今やってるから。",
    "Lagi aku kerjain, sabar ya.": "今頑張ってるから、もう少し待ってね。",
    "Aku dengerin kok, cerita aja.": "うん、聞いてるよ。話して。",
}

DEFAULT_ANIM = "neutral"

# agent_core.py's ReActLoop.MAX_STEPS is 3, and it ALWAYS takes 2-3 real
# LLM-call steps for routine mood/expression/motion selection — not just
# for "heavy" data lookups. Setting mid_step_threshold at MAX_STEPS + 1
# means the step-based trigger effectively never fires during normal
# character behavior, only for forks with a higher MAX_STEPS or repeated
# tool calls beyond the norm.
DEFAULT_MID_STEP_THRESHOLD = 4
DEFAULT_MID_ELAPSED_THRESHOLD_S = 8.0


def _seg(ind: str, jp: str, anim: str) -> Dict:
    return {"ind": ind, "jp": jp, "anim": anim}


def make_full_generate(
    agent,  # agent_core.StatefulAgent instance (has .react, .state, .user_mgr)
    classify_client,
    streaming_client,
    translate_one: Optional[Callable] = None,
    tool_table: Optional[ToolTable] = None,
    default_anim: str = DEFAULT_ANIM,
    ack_budget_s: float = DEFAULT_BUDGET_S,
    mid_step_threshold: int = DEFAULT_MID_STEP_THRESHOLD,
    mid_elapsed_threshold_s: float = DEFAULT_MID_ELAPSED_THRESHOLD_S,
    native_speaks_target_language: bool = False,
    generation_language_instruction: Optional[str] = None,
    enable_tool_cache: bool = True,
    cache_dir: str = "cache",
    char_dir: Optional[str] = None,
):
    """Builds a `full_generate`-compatible function bound to a specific
    `agent` (StatefulAgent) + LLM clients. `agent.react` is reused across
    calls exactly like the original — `ReActLoop` is a persistent object
    whose `.run()` gets invoked once per turn, not recreated each time.

    `native_speaks_target_language`: set True only if your persona is
    authored to output Japanese (or whatever `speak`/TTS needs) directly
    — skips the translate-for-TTS step. Default False matches the common
    L2D case (persona speaks its own natural language, e.g. Indonesian).

    `enable_tool_cache`: if a user asks essentially the same question
    again within the cache TTL (see tool_cache.py, default 1h), the
    ReAct tool-calling loop (2-3 LLM round-trips) is skipped and the
    previous observations are reused — final response text still
    generates fresh, only the slow tool-reasoning part is skipped.
    """
    _tool_caches: Dict[str, ToolCache] = {}
    _char_mems: Dict[str, object] = {}

    def _get_tool_cache(cid: str) -> ToolCache:
        if cid not in _tool_caches:
            _tool_caches[cid] = ToolCache(cid, cache_dir=cache_dir)
        return _tool_caches[cid]

    def _get_char_memory(cid: str, char_data: Dict):
        if cid not in _char_mems:
            import character_memory  # flat import — legacy/ is on sys.path when this module loads
            try:
                _char_mems[cid] = character_memory.load(cid, char_data, char_dir=char_dir)
            except Exception:
                _char_mems[cid] = None
        return _char_mems[cid]

    def full_generate(
        message: str,
        user_mem,
        char_name: str = "",
        char_data: Optional[Dict] = None,
        username: str = "",
        stall_callback: Optional[Callable[[Dict], None]] = None,
        segment_callback: Optional[Callable[[Dict], None]] = None,
    ) -> Tuple[List[Dict], str]:
        char_data = char_data or {}
        cid = character_id(char_data) if char_data else (char_name or "default").lower()
        chat_hist = getattr(agent, "chat_hist", None)
        user_id = getattr(user_mem, "user_id", None) if user_mem is not None else None

        collected: List[Dict] = []
        pending_captions: Dict[int, str] = {}
        caption_idx = {"i": 0}
        dominant_holder = {"anim": default_anim}

        async def _run() -> None:
            reporter = StepReporter()
            trigger = f"user={username} chat={message!r}"

            def build_context() -> str:
                memory_ctx = ""
                if user_mem is not None:
                    memory_ctx = "; ".join(user_mem.get_context_lines())

                # FIX 2026-08: history_block was never populated — chat_hist
                # was created and handed to StatefulAgent but nothing ever
                # read from it when building the prompt, so the model had
                # zero awareness of anything said earlier in the
                # conversation, even seconds ago.
                history_block = ""
                if chat_hist is not None:
                    try:
                        msgs = chat_hist.get_messages(current_user_id=user_id, current_username=username)
                        history_block = "\n".join(
                            f"{'A' if m['role'] == 'assistant' else 'U'}: {m['content']}" for m in msgs
                        )
                    except Exception:
                        pass

                # FIX 2026-08: tool-call results (e.g. get_time_context)
                # were computed by the ReAct loop and stored in
                # agent.state.recent_observations, but never actually
                # reached the final response-generation prompt — the model
                # was answering blind to its own tool results and just
                # hallucinating instead (e.g. wrong day/time despite the
                # correct one being one attribute access away).
                observations_block = ""
                if hasattr(agent, "state"):
                    obs = list(getattr(agent.state, "recent_observations", []) or [])
                    if obs:
                        observations_block = "\n".join(obs[-5:])

                # FIX 2026-08: character_memory.bin (relationship
                # progression, character-side facts/wants — section 12.3
                # of the architecture doc) was never read into context at
                # all, even though the file gets created/loaded at
                # character-select time. Read-only for now; see
                # `_update_character_memory` below for the write side.
                char_mem_block = ""
                cm = _get_char_memory(cid, char_data)
                if cm is not None:
                    lines = []
                    if getattr(cm, "attributes", None):
                        lines += [f"{k}: {v}" for k, v in cm.attributes.items()]
                    if getattr(cm, "wants", None):
                        lines += [f"(want) {w['text']}" for w in cm.wants[-3:]]
                    if getattr(cm, "custom_facts", None):
                        lines += [f"(fact) {f['text']}" for f in cm.custom_facts[-3:]]
                    char_mem_block = "\n".join(lines)

                return build_context_and_directive(
                    char_data,
                    current_message=message,
                    username=username,
                    memory_context=memory_ctx,
                    history_block=history_block,
                    observations_block=observations_block,
                    character_memory_block=char_mem_block,
                )

            tool_cache = _get_tool_cache(cid) if enable_tool_cache else None
            cached_observations = tool_cache.get(message) if tool_cache else None

            if cached_observations is not None:
                # Cache hit: skip the 2-3-LLM-call ReAct tool loop
                # entirely and reuse last time's tool observations for
                # this (character, near-identical message) pair. Final
                # response text below still generates fresh.
                async def _cached_task_factory() -> str:
                    agent.state.recent_observations = cached_observations
                    return build_context()
                main_task_factory = _cached_task_factory
            else:
                async def _fresh_task_factory() -> str:
                    ctx = await run_react_and_build_context(agent.react, trigger, build_context, reporter=reporter)
                    if tool_cache is not None:
                        tool_cache.put(message, list(getattr(agent.state, "recent_observations", []) or []))
                    return ctx
                main_task_factory = _fresh_task_factory

            async def speak(text: str, stage: str) -> None:
                if stage in ("awal", "tengah"):
                    if stall_callback:
                        jp_text = _ID_TO_JP_STALL.get(text, text)
                        stall_callback(_seg(text, jp_text, dominant_holder["anim"]))
                    return
                # stage == "akhir": `text` here is ALREADY whatever
                # speak()/TTS needs (translated to JP when
                # native_speaks_target_language=False, which is the
                # common case — see run_turn's speak_needs_translation).
                #
                # Which branch (this one, or caption_sink below) arrives
                # first for a given index is NOT fixed — it depends on
                # which direction translation runs (translation adds
                # latency to whichever side needs it). `pending_captions`
                # + `caption_idx` together make the index-based pairing
                # symmetric: whichever side arrives first for index i
                # either fills in the other side immediately (if it's
                # already there) or leaves a placeholder for the other
                # side to pick up later.
                idx = len(collected)
                ind = pending_captions.pop(idx, "")
                seg = _seg(ind, text, dominant_holder["anim"])
                collected.append(seg)
                if segment_callback:
                    segment_callback(seg)

            async def caption_sink(caption_text: str) -> None:
                idx = caption_idx["i"]
                caption_idx["i"] += 1
                if idx < len(collected):
                    collected[idx]["ind"] = caption_text
                else:
                    pending_captions[idx] = caption_text

            _translate_one = translate_one or wrap_sync_translator(lambda t: t)

            await run_turn(
                classify_client,
                streaming_client,
                message,
                main_task_factory,
                speak,
                _translate_one,
                caption_sink=caption_sink,
                character_id=cid,
                tool_table=tool_table,
                reporter=reporter,
                ack_budget_s=ack_budget_s,
                mid_step_threshold=mid_step_threshold,
                mid_elapsed_threshold_s=mid_elapsed_threshold_s,
                speak_needs_translation=not native_speaks_target_language,
                generation_language_instruction=generation_language_instruction,
            )

            # FIX 2026-08: nothing ever called chat_hist.add() in this
            # pipeline, so {char_name}.history.json stayed empty forever
            # regardless of how long a conversation ran.
            if chat_hist is not None:
                try:
                    chat_hist.add("user", message, username=username, user_id=user_id)
                    reply_text = " ".join(seg.get("ind", "") for seg in collected if seg.get("ind"))
                    if reply_text:
                        chat_hist.add("assistant", reply_text)
                except Exception:
                    pass

            # FIX 2026-08: `save_user_note` exists as a tool, but the model
            # only calls it if it "decides to" mid-ReAct-loop — in practice
            # it very often doesn't, even for explicit statements like a
            # nickname request, and there was no fallback. This mirrors
            # section 13 "Reflection" of the architecture doc: a cheap,
            # separate pass whose only job is "did the user state a
            # durable fact?", independent of whether the chat model
            # decided to act on it.
            if user_mem is not None:
                await _reflect_and_persist(message, user_mem)

            # FIX 2026-08: character_memory.bin was loaded (via
            # _get_char_memory, used in build_context above) but nothing
            # ever wrote back to it — the file existed but was 100%
            # static regardless of how the relationship/conversation
            # evolved. Write side kept intentionally simple (no extra LLM
            # call) for now: tracks interaction count + last topic so the
            # wiring is real and visible in the .bin file, without
            # inventing untested NLP-derived relationship logic.
            cm = _get_char_memory(cid, char_data)
            if cm is not None:
                try:
                    count = int(cm.get_field("interaction_count", "0") or "0")
                    cm.set_field("interaction_count", str(count + 1))
                    cm.set_field("last_message_from_user", message[:120])
                    import character_memory  # flat import, legacy/ already on sys.path here
                    character_memory.save(cm, char_dir=char_dir)
                except Exception:
                    pass

        async def _reflect_and_persist(user_message: str, user_mem_obj) -> None:
            try:
                prompt = (
                    "Pesan user: " + user_message + "\n\n"
                    "Apakah pesan ini mengandung FAKTA baru & eksplisit tentang "
                    "user (nama panggilan, tanggal lahir, preferensi, pekerjaan, "
                    "dsb) yang layak diingat jangka panjang? Kalau ya, balas HANYA "
                    "dengan fakta itu dalam satu kalimat pendek (bahasa Indonesia). "
                    "Kalau tidak ada fakta baru, balas persis: NONE"
                )
                fact = await asyncio.to_thread(
                    classify_client.complete, prompt, temperature=0.0, max_tokens=60,
                )
                fact = (fact or "").strip()
                if fact and fact.upper() != "NONE":
                    user_mem_obj.add_info(fact)
            except Exception:
                pass

        asyncio.run(_run())
        return collected, dominant_holder["anim"]

    return full_generate
