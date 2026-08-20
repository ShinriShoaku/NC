"""[response tengah] — a timer/step-based mid-response nudge for tool
executions that run long, WITHOUT any extra LLM call.

Design intent: [response tengah] should only fire when the background
task (ReAct loop / tool execution) is taking noticeably longer than
[response awal] already implied — either by wall-clock elapsed time or
by ReAct step count, whichever crosses its threshold first. If the
background task finishes before either threshold, nothing fires (so
short tool calls stay silent between [awal] and [akhir], same as today).

This module is deliberately decoupled from any concrete ReAct
implementation: it watches an `asyncio.Task` plus an optional
`StepReporter` that the ReAct loop can push step numbers into as it
goes. Wire it up to the real `agent_core.py` port later by having the
ReAct loop call `await reporter.report_step(n)` after each
THINK/ACT/OBS cycle — this module doesn't need to know anything else
about how that loop works.

The watcher fires AT MOST ONCE per call. It never touches or cancels
`main_task` itself (that keeps running regardless of what this module
decides) — it only manages its own internal timer/step-listener tasks.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Callable, Optional

from .phrase_bank import pick_ack

DEFAULT_STEP_THRESHOLD = 2
DEFAULT_ELAPSED_THRESHOLD_S = 4.0

# Mid-response reuses category=2 (tool_heavy), variant=1 in the phrase
# bank — variant=0 is already used by [response awal] for the same
# category, so this keeps the character from repeating itself if both
# stages fire in the same turn.
_DEFAULT_MID_CATEGORY = 2
_DEFAULT_MID_VARIANT = 1


class StepReporter:
    """Bridges progress from a running background task (e.g. a ReAct
    loop) to the mid-response watcher, without the watcher needing to
    know anything about how that task is implemented."""

    def __init__(self):
        self._queue: "asyncio.Queue[int]" = asyncio.Queue()
        self.current_step: int = 0

    async def report_step(self, step: int) -> None:
        self.current_step = step
        await self._queue.put(step)

    async def _next_step(self) -> int:
        return await self._queue.get()


@dataclass
class MidResponseDecision:
    fired: bool
    text: Optional[str]
    reason: str  # step_threshold | elapsed_threshold | task_finished_first | no_phrase_available
    elapsed_s: float


def _default_phrase_picker(character_id: str) -> Callable[[], Optional[str]]:
    return lambda: pick_ack(character_id, _DEFAULT_MID_CATEGORY, _DEFAULT_MID_VARIANT)


async def watch_mid_response(
    main_task: "asyncio.Task",
    character_id: str = "default",
    reporter: Optional[StepReporter] = None,
    step_threshold: int = DEFAULT_STEP_THRESHOLD,
    elapsed_threshold_s: float = DEFAULT_ELAPSED_THRESHOLD_S,
    phrase_picker: Optional[Callable[[], Optional[str]]] = None,
) -> MidResponseDecision:
    """Race `main_task` against step/elapsed thresholds.

    Returns a decision telling the caller whether to speak a
    mid-response line. Does not await or cancel `main_task` — the
    caller owns its lifecycle; this only observes it.
    """
    if phrase_picker is None:
        phrase_picker = _default_phrase_picker(character_id)

    start = time.monotonic()
    timer_task = asyncio.create_task(asyncio.sleep(elapsed_threshold_s))
    step_task = asyncio.create_task(reporter._next_step()) if reporter is not None else None

    pending = {main_task, timer_task}
    if step_task is not None:
        pending.add(step_task)

    try:
        while True:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)

            if main_task in done:
                return MidResponseDecision(
                    fired=False,
                    text=None,
                    reason="task_finished_first",
                    elapsed_s=time.monotonic() - start,
                )

            if timer_task in done:
                text = phrase_picker()
                return MidResponseDecision(
                    fired=text is not None,
                    text=text,
                    reason="elapsed_threshold" if text is not None else "no_phrase_available",
                    elapsed_s=time.monotonic() - start,
                )

            if step_task is not None and step_task in done:
                step = step_task.result()
                if step >= step_threshold:
                    text = phrase_picker()
                    return MidResponseDecision(
                        fired=text is not None,
                        text=text,
                        reason="step_threshold" if text is not None else "no_phrase_available",
                        elapsed_s=time.monotonic() - start,
                    )
                # Below threshold — keep listening for the next step.
                step_task = asyncio.create_task(reporter._next_step())
                pending.add(step_task)
    finally:
        # Clean up whichever of our own auxiliary tasks are still
        # outstanding. main_task is never touched here.
        for t in pending:
            if t is not main_task and not t.done():
                t.cancel()
