"""Sentence-level segmentation of a streaming token/chunk feed.

Splits an async stream of raw text chunks into complete sentences as
soon as a sentence-ending punctuation mark is seen, so downstream
consumers (TTS) can start on sentence 1 before the model has finished
generating sentence 3. Works for BOTH Japanese full-width punctuation
(。！？…) and ASCII punctuation (. ! ?) — the character's native output
language depends on how its persona prompt is authored (some speak JP
directly, some speak Indonesian/English with JP flavor words translated
separately for TTS), so this segmenter doesn't assume either.

ASCII "." is guarded against decimal numbers / thousands separators
(e.g. "Rp1.000", "20.5") — a period immediately followed by a digit is
NOT treated as a sentence end.

The trailing partial sentence (no ending punctuation reached before the
stream closes — e.g. the model's last sentence, or a `max_tokens`
cutoff) is still flushed once the source is exhausted, so no text is
ever silently dropped.

Doubled-up closing punctuation (e.g. "…。", or "!?") can land split
across two chunk boundaries — the first chunk ends right after "…", the
next chunk starts with "。" alone. Cutting on every ender naively would
yield a standalone "。" as its own "sentence", which is meaningless.
Segments with no actual letter/kana/kanji/digit content are dropped
rather than yielded.
"""
from __future__ import annotations

from typing import AsyncIterator, Optional

SENTENCE_ENDERS = ("。", "！", "？", "…", ".", "!", "?")
_ASCII_PERIOD = "."


async def segment_sentences(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    buffer = ""
    async for chunk in chunks:
        buffer += chunk
        while True:
            cut = _find_first_ender(buffer)
            if cut is None:
                break
            sentence, buffer = buffer[: cut + 1], buffer[cut + 1 :]
            sentence = sentence.strip()
            if sentence and _has_content(sentence):
                yield sentence

    tail = buffer.strip()
    if tail and _has_content(tail):
        yield tail


def _find_first_ender(text: str) -> Optional[int]:
    best: Optional[int] = None
    for ender in SENTENCE_ENDERS:
        idx = text.find(ender)
        while idx != -1:
            if ender == _ASCII_PERIOD and _looks_like_decimal(text, idx):
                idx = text.find(ender, idx + 1)
                continue
            if best is None or idx < best:
                best = idx
            break
    return best


def _looks_like_decimal(text: str, period_idx: int) -> bool:
    """True if the '.' at `period_idx` is immediately followed by a
    digit (e.g. "1.000", "20.5") — not a sentence end."""
    next_idx = period_idx + 1
    return next_idx < len(text) and text[next_idx].isdigit()


def _has_content(text: str) -> bool:
    """True if `text` contains at least one letter/kana/kanji/digit —
    i.e. isn't just punctuation left over from a split closing mark."""
    return any(ch.isalnum() for ch in text)
