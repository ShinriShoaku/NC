"""
core/result.py
The contract between the Response Engine and the Output layer
(section 17/18). Live2D/TTS/Playback must only ever see
PresentationCommand — never prompts, memory, or classifier internals.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class Segment:
    """One spoken/displayed chunk: native text + translated text + anim tag."""
    text: str
    translated_text: str = ""
    emotion: str = "neutral"
    motion: str = ""


@dataclass
class PresentationCommand:
    """
    Example (section 17):
        {"text": "Hmm... begitu ya.", "emotion": "amused",
         "motion": "smile", "priority": "normal"}
    """
    text: str
    emotion: str = "neutral"
    motion: str = ""
    expression: str = ""
    priority: str = "normal"
    segments: List[Segment] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineResult:
    """Return value of the AI pipeline, handed to output/orchestrator.py."""
    dominant_emotion: str
    commands: List[PresentationCommand]
    raw: Any = None  # legacy raw payload — debugging/tests only, never read by live/
