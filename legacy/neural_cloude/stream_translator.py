"""Fan out the JP sentence stream from `soul_generator.py` to two
independent consumers:

  - TTS: reads JP sentences directly, zero extra latency (this is the
    whole point of generating JP-first instead of ID-then-translate).
  - Caption/log translator: JP -> ID, for on-screen display or chat
    logs. Allowed to lag slightly behind audio since it's purely
    cosmetic — it must never sit on the critical audio path.

`tee()` is the mechanism that decouples them: each consumer gets its own
queue fed by a single background pump, so a slow translator consumer
only grows its own queue rather than blocking (or being blocked by) the
TTS consumer reading the same source.
"""
from __future__ import annotations

import asyncio
from typing import AsyncIterator, Awaitable, Callable, List, TypeVar

T = TypeVar("T")

_SENTINEL = object()


async def tee(source: AsyncIterator[T], n: int = 2) -> List[AsyncIterator[T]]:
    """Split one async iterator into `n` independent async iterators.
    Each receives every item from `source` at its own pace."""
    queues: List["asyncio.Queue"] = [asyncio.Queue() for _ in range(n)]

    async def pump():
        try:
            async for item in source:
                for q in queues:
                    await q.put(item)
        finally:
            for q in queues:
                await q.put(_SENTINEL)

    asyncio.create_task(pump())

    async def consume(q: "asyncio.Queue"):
        while True:
            item = await q.get()
            if item is _SENTINEL:
                return
            yield item

    return [consume(q) for q in queues]


def wrap_sync_translator(fn: Callable[[str], str]) -> Callable[[str], Awaitable[str]]:
    """Wrap a blocking sync translate function (e.g. built on top of the
    existing `LLMClient.complete`) so it can run inside the async
    `translate_stream` pipeline without blocking the event loop — and
    therefore without blocking the TTS branch reading the same tee'd
    source."""

    async def _call(text: str) -> str:
        return await asyncio.to_thread(fn, text)

    return _call


async def translate_stream(
    segments: AsyncIterator[str],
    translate_one: Callable[[str], Awaitable[str]],
) -> AsyncIterator[str]:
    """Translate each incoming JP segment to ID, in arrival order. Meant
    to run on its own `tee`'d branch, so its latency never blocks the
    TTS branch reading the same underlying source."""
    async for jp_segment in segments:
        yield await translate_one(jp_segment)
