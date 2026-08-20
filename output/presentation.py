"""
output/presentation.py — Output Orchestrator's core transform (section 17).

    Response -> Output Orchestrator -> PresentationCommand

Single place that turns a legacy `(segments, dominant_emotion)` pair
(the shape returned by `full_generate` / `StatefulAgent.handle_*`) into
the new `PresentationCommand` contract. `ai/generator.py` and
`agent/runtime.py` both delegate here instead of building the contract
twice (Principle #1: one responsibility per concern, even a small one).
"""
from __future__ import annotations

from typing import Dict, List

from core.result import PipelineResult, PresentationCommand, Segment


def from_legacy_segments(segments: List[Dict], dominant: str) -> PipelineResult:
    commands = [
        PresentationCommand(
            text=seg.get("ind", ""),
            emotion=dominant,
            motion=seg.get("anim", "neutral"),
            segments=[
                Segment(
                    text=seg.get("ind", ""),
                    translated_text=seg.get("jp", ""),
                    emotion=dominant,
                    motion=seg.get("anim", "neutral"),
                )
            ],
        )
        for seg in segments
    ]
    return PipelineResult(dominant_emotion=dominant, commands=commands, raw=segments)
