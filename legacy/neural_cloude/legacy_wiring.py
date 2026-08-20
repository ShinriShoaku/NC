"""One-stop wiring helper used by the patched `liveDesktop.py` /
`liveServer.py` — builds a ready-to-use `full_generate`-compatible
function from just a character name + character.json dict, using
`config.py`'s real per-pass endpoint routing (`_get_endpoint`).

Assumes `config`, `memory`, `model_memory`, `chat_history`, `agent_core`
are importable (flat style — same directory as the calling script, i.e.
your real repo root).
"""
from __future__ import annotations

from typing import Callable, Optional

from .fast_classify import ToolTable
from .legacy_full_generate import make_full_generate
from .llm_client import OpenAICompatClient
from .stream_translator import wrap_sync_translator


def _register_custom_tool(registry, agent_core_mod, mcp_tools_mod, tool_def: dict) -> None:
    """Wraps one entry from mcp_custom_tools.json as a real AgentTool,
    reusing mcp_tools.py's existing HTTP-call execution logic
    (`_run_custom_tool`) instead of re-implementing it."""
    name = tool_def.get("name")
    if not name:
        return
    params = tool_def.get("params", [])
    args_schema = {p["name"]: p.get("type", "string") for p in params if p.get("name")}

    def _func(**kwargs) -> str:
        return mcp_tools_mod._run_custom_tool(tool_def, kwargs)

    registry.register(agent_core_mod.AgentTool(
        name=name,
        domain=agent_core_mod.ToolDomain.COGNITIVE,
        description=(tool_def.get("description") or "")[:60],
        func=_func,
        args_schema=args_schema,
    ))


def build_full_generate_for(
    char_name: str,
    character: dict,
    memory_dir: str = ".",
    model_memory_dir: str = ".",
    chat_hist_dir: str = ".",
    tool_table: Optional[ToolTable] = None,
):
    """Constructs UserMemoryManager/ModelMemory/ChatHistory/StatefulAgent
    + the LLM clients (routed per `config.py`'s CALL_ROUTING) and returns
    a `full_generate`-compatible function ready to bind as the
    module-level `full_generate` name in `liveDesktop.py`/`liveServer.py`.

    Returns: (full_generate, agent, model_mem, user_mgr, chat_hist,
    streaming_client, translate_one)
    """
    import agent_core
    import chat_history
    import config
    import mcp_tools
    import memory
    import model_memory

    user_mgr = memory.UserMemoryManager(storage_dir=memory_dir, max_cache=200)
    model_mem = model_memory.ModelMemory(char_name, storage_dir=model_memory_dir)
    chat_hist = chat_history.ChatHistory(char_name, storage_dir=chat_hist_dir)
    agent = agent_core.StatefulAgent(user_mgr, model_mem, chat_hist, None, char_name=char_name)

    # FIX 2026-08: custom tools defined in mcp_custom_tools.json (edited
    # via Settings UI) were only ever wired into the OLD main.py pipeline
    # (mcp_tools.RouterExecutor) — the ReAct-based agent_core.ToolRegistry
    # actually used by this (neural_cloude) pipeline never saw them, so
    # they were silently unreachable from chat regardless of what was in
    # that file. Registered here as real AgentTools so they show up in
    # the same [AGENT] tool-call log as the built-in tools.
    for custom_tool in mcp_tools.load_custom_tools():
        _register_custom_tool(agent.registry, agent_core, mcp_tools, custom_tool)

    classify_ep = config._get_endpoint("category")
    soul_ep = config._get_endpoint("soul")
    classify_client = OpenAICompatClient(base_url=classify_ep["url"], model=classify_ep["model"])
    streaming_client = OpenAICompatClient(base_url=soul_ep["url"], model=soul_ep["model"])

    translate_ep = config._get_endpoint("trans")
    translate_client = OpenAICompatClient(base_url=translate_ep["url"], model=translate_ep["model"])
    translate_one = wrap_sync_translator(
        lambda native_text: translate_client.complete(
            f"Terjemahkan ke bahasa Jepang, natural (JAWAB HANYA hasil terjemahan): {native_text}",
            temperature=0.3,
            max_tokens=200,
        )
    )

    full_generate = make_full_generate(
        agent, classify_client, streaming_client,
        translate_one=translate_one, tool_table=tool_table,
    )
    return full_generate, agent, model_mem, user_mgr, chat_hist, streaming_client, translate_one
