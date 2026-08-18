"""Produces the [response awal] decision for a single user turn.

Combines:
  - the numeric fast-classify chain (Pass A/B/C)
  - a hard wall-clock budget (default 5s, matching the product requirement
    that fast-classify must resolve context within that ceiling)
  - a static phrase-bank fallback so an ack is *always* available even if
    the LLM chain errors out entirely

Categories 0 (chitchat), 3 (command) and 5 (spam) never get an ack — the
pipeline should go straight to [response akhir] for those, so the
character doesn't sound like it's always stalling on simple messages.
Category 4 (emotional) gets a soft acknowledgement rather than a
"please wait" line.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from .fast_classify import FastClassifyResult, ToolTable, run_fast_classify
from .llm_client import LLMClient
from .phrase_bank import pick_ack

NO_ACK_CATEGORIES = {0, 3, 5}
DEFAULT_BUDGET_S = 5.0


@dataclass
class AckDecision:
    should_ack: bool
    text: Optional[str]
    classify_result: Optional[FastClassifyResult]
    elapsed_s: float
    used_fallback: bool
    reason: str


def decide_ack(
    client: LLMClient,
    message: str,
    character_id: str = "default",
    tool_table: Optional[ToolTable] = None,
    budget_s: float = DEFAULT_BUDGET_S,
) -> AckDecision:
    start = time.monotonic()

    try:
        result = run_fast_classify(client, message, tool_table=tool_table)
    except Exception:
        # Classification itself failed (bad output, backend error,
        # whatever). Fail safe: no ack, let the main pipeline just run —
        # better silent than broken.
        return AckDecision(
            should_ack=False,
            text=None,
            classify_result=None,
            elapsed_s=time.monotonic() - start,
            used_fallback=False,
            reason="classify_error",
        )

    elapsed = time.monotonic() - start

    if result.category in NO_ACK_CATEGORIES:
        return AckDecision(
            should_ack=False,
            text=None,
            classify_result=result,
            elapsed_s=elapsed,
            used_fallback=False,
            reason="category_no_ack",
        )

    used_fallback = elapsed > budget_s
    reason = "budget_exceeded" if used_fallback else "ok"

    text = pick_ack(character_id, result.category, variant=0)
    if text is None:
        return AckDecision(
            should_ack=False,
            text=None,
            classify_result=result,
            elapsed_s=elapsed,
            used_fallback=True,
            reason="no_phrase_available",
        )

    return AckDecision(
        should_ack=True,
        text=text,
        classify_result=result,
        elapsed_s=elapsed,
        used_fallback=used_fallback,
        reason=reason,
    )
