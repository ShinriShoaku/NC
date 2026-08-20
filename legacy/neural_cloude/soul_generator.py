"""[response akhir]: generate the character's reply, streamed out
sentence-by-sentence so TTS can start on sentence 1 before generation
finishes.

Two usage patterns, depending on how the character's persona prompt
(the `soul_final_system`-style system directive) was authored:

  1. **Persona already outputs the target voice language directly**
     (e.g. a persona written to speak Japanese natively). Use
     `generate_soul_jp()` — appends a "reply in Japanese" instruction on
     top of the context, removing a separate generate-then-translate
     pass entirely.

  2. **Persona outputs its OWN natural language (e.g. Indonesian, with
     Japanese flavor interjections like "ARA~"/"Fufu~"), and a SEPARATE
     language (e.g. full Japanese) is only needed for TTS.** This is the
     common case for personas whose system prompt was authored with
     language-specific idiom (see a character.json's "GAYA BICARA" style
     notes, often written assuming Indonesian output). Forcing a hard
     language override on top of that prompt produces inconsistent,
     sometimes garbled output — the model ends up fighting between "obey
     your persona's authored voice" and "but respond only in language X"
     instructions, which is exactly what happened in practice: some
     sentences came out as real Japanese, others as Indonesian text with
     a "JP" label slapped on. Use `generate_soul()` (no language
     override) to let the character speak its native language, then
     translate per-sentence downstream — see
     `output_orchestrator.run_turn(..., speak_needs_translation=True)` —
     still streamed/segmented, just translated on the way to TTS instead
     of forced at generation time.

If you're not sure which applies: read the persona's system prompt. If
it's written to explicitly produce Japanese output, use
`generate_soul_jp`. If it's written in/for another language (common for
L2D-style character.json personas), use `generate_soul` instead and
translate downstream.
"""
from __future__ import annotations

from typing import AsyncIterator, Optional, Protocol

from .text_segmenter import segment_sentences

JP_LANGUAGE_INSTRUCTION = (
    "\n\nPENTING: Balas HANYA dalam bahasa Jepang, natural sesuai karakter. "
    "Jangan tambahkan terjemahan, romaji, atau catatan apapun."
)

# Old name, kept for backward compatibility.
SOUL_PROMPT_SUFFIX = JP_LANGUAGE_INSTRUCTION


class StreamingLLMClient(Protocol):
    def stream_complete(
        self, prompt: str, *, temperature: float = 0.7, max_tokens: int = 512
    ) -> AsyncIterator[str]:
        ...


def build_prompt(context_and_directive: str, language_instruction: Optional[str] = None) -> str:
    """`context_and_directive` is assembled upstream (memory, chat
    history, persona directive, etc). `language_instruction`, if given,
    is appended as-is — pass None (the default) to let the persona speak
    whatever language it was authored in, unmodified."""
    if language_instruction:
        return context_and_directive + language_instruction
    return context_and_directive


def build_soul_prompt(context_and_directive: str) -> str:
    """Backward-compatible alias — forces the JP instruction. See the
    module docstring: only appropriate if the persona was authored to
    speak Japanese directly."""
    return build_prompt(context_and_directive, JP_LANGUAGE_INSTRUCTION)


async def generate_soul(
    client: StreamingLLMClient,
    context_and_directive: str,
    language_instruction: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 512,
) -> AsyncIterator[str]:
    """Yields complete sentences in whatever language the persona
    naturally speaks — no language override unless `language_instruction`
    is explicitly given."""
    prompt = build_prompt(context_and_directive, language_instruction)
    chunks = client.stream_complete(prompt, temperature=temperature, max_tokens=max_tokens)
    async for sentence in segment_sentences(chunks):
        yield sentence


async def generate_soul_jp(
    client: StreamingLLMClient,
    context_and_directive: str,
    temperature: float = 0.7,
    max_tokens: int = 512,
) -> AsyncIterator[str]:
    """Backward-compatible: forces JP output. See module docstring for
    when this is (and isn't) the right choice — most L2D-style personas
    are NOT authored for this and should use `generate_soul` instead."""
    async for sentence in generate_soul(
        client, context_and_directive, JP_LANGUAGE_INSTRUCTION, temperature, max_tokens
    ):
        yield sentence
