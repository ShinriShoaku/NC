"""Adapter: converts `tool_compiler.load_compiled_tools()`'s output
({name: meta}, meta already having alias/short_desc/args_schema/
trigger_phrases from the old pipeline's LLM-generated tool metadata)
into the `numeric_id`-keyed list format `fast_classify.ToolTable`
expects — this is the "tinggal tambah field numeric_id" piece promised
back when `ToolTable` was first designed.

Usage (once `neural_cloude/legacy` is on sys.path):

    import tool_compiler
    from neural_cloude.legacy_tools import numeric_tool_table_from_compiled

    compiled = tool_compiler.load_compiled_tools()
    tool_table = numeric_tool_table_from_compiled(compiled)  # ToolTable instance
"""
from __future__ import annotations

from typing import Dict, List

from .fast_classify import ToolTable


def compiled_tools_to_numeric_list(compiled: Dict[str, dict]) -> List[dict]:
    """Pure data transform — sorted by name for a stable, deterministic
    numeric_id assignment across runs (so the same tool doesn't get a
    different id just because dict iteration order changed)."""
    numeric_list = []
    for i, name in enumerate(sorted(compiled.keys()), start=1):
        meta = compiled[name]
        numeric_list.append({
            "numeric_id": i,
            "name": name,
            "short_desc": meta.get("short_desc", ""),
            "args_schema": meta.get("args_schema", []),
            # kept for reference/debugging, not required by ToolTable itself
            "alias": meta.get("alias", ""),
            "trigger_phrases": meta.get("trigger_phrases", []),
        })
    return numeric_list


def numeric_tool_table_from_compiled(compiled: Dict[str, dict]) -> ToolTable:
    return ToolTable(compiled_tools_to_numeric_list(compiled))
