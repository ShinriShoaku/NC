"""neural_cloude — redesign L2D pipeline: fast ack lane + JP-first soul gen.

This package currently implements stage 1 of the redesign: the
[response awal] fast-ack lane (numeric multi-pass classifier + phrase
bank + budgeted decision). Later stages ([response tengah], JP-first
soul generation, streaming JP->ID translation, output orchestration)
build on top of this.
"""

from .ack_manager import AckDecision, decide_ack
from .agent_bridge import ReActLoopProtocol, make_main_task_factory, run_react_and_build_context
from .character_prompt import build_context_and_directive as build_character_context
from .character_prompt import character_id, load_character
from .fast_classify import FastClassifyResult, ToolTable, run_fast_classify
from .legacy_full_generate import make_full_generate
from .legacy_tools import compiled_tools_to_numeric_list, numeric_tool_table_from_compiled
from .legacy_tts import make_synthesize_fn, request_tts_sync, tts_to_tempfile
from .legacy_wiring import build_full_generate_for
from .live2d_speak_adapter import Live2DLipsyncClient, make_speak_fn
from .llm_client import FakeLLMClient, FakeStreamingLLMClient, LLMClient, OpenAICompatClient
from .mid_response import MidResponseDecision, StepReporter, watch_mid_response
from .output_orchestrator import TurnResult, run_turn
from .opening_closing import generate_closing, generate_opening, generate_thanks
from .soul_generator import build_soul_prompt, generate_soul_jp
from .stream_translator import tee, translate_stream, wrap_sync_translator
from .text_segmenter import segment_sentences

__all__ = [
    "AckDecision",
    "decide_ack",
    "ReActLoopProtocol",
    "make_main_task_factory",
    "run_react_and_build_context",
    "build_character_context",
    "character_id",
    "load_character",
    "FastClassifyResult",
    "ToolTable",
    "run_fast_classify",
    "make_full_generate",
    "build_full_generate_for",
    "compiled_tools_to_numeric_list",
    "numeric_tool_table_from_compiled",
    "make_synthesize_fn",
    "request_tts_sync",
    "tts_to_tempfile",
    "Live2DLipsyncClient",
    "make_speak_fn",
    "FakeLLMClient",
    "FakeStreamingLLMClient",
    "LLMClient",
    "OpenAICompatClient",
    "MidResponseDecision",
    "StepReporter",
    "watch_mid_response",
    "build_soul_prompt",
    "generate_soul_jp",
    "segment_sentences",
    "tee",
    "translate_stream",
    "wrap_sync_translator",
    "TurnResult",
    "run_turn",
    "generate_opening",
    "generate_closing",
    "generate_thanks",
]
