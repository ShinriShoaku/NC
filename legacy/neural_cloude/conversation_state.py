"""Fast, non-LLM pass: tone/urgency/mentioned-user detection.

Ported from the old L2D `conversation_state.py`'s heuristic parts, but
stripped of anything that needed an LLM call. This is pure regex/keyword
matching (~0ms) and runs in parallel with Pass A (category classify)
rather than competing with it for the same budget.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MENTION_RE = re.compile(r"@(\w+)")

HOSTILE_WORDS = {"bodoh", "goblok", "tolol", "bego", "anjing", "kontol"}
SAD_WORDS = {"sedih", "capek", "lelah", "nangis", "putus", "kecewa"}
PLAYFUL_WORDS = {"wkwk", "haha", "lol", "wkwkwk", "xd"}
URGENT_WORDS = {"cepat", "sekarang", "urgent", "tolong banget", "buruan"}


@dataclass
class RuleState:
    tone: str = "neutral"  # friendly, neutral, hostile, playful, sad
    urgency: str = "normal"  # normal, high
    mentioned_users: list[str] = field(default_factory=list)
    has_question_mark: bool = False


def analyze(text: str) -> RuleState:
    lowered = text.lower()

    tone = "neutral"
    if any(w in lowered for w in HOSTILE_WORDS):
        tone = "hostile"
    elif any(w in lowered for w in SAD_WORDS):
        tone = "sad"
    elif any(w in lowered for w in PLAYFUL_WORDS):
        tone = "playful"

    urgency = "high" if any(w in lowered for w in URGENT_WORDS) else "normal"

    return RuleState(
        tone=tone,
        urgency=urgency,
        mentioned_users=MENTION_RE.findall(text),
        has_question_mark="?" in text,
    )
