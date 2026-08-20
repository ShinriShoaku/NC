"""Bridges the SYNC, thread-based ReAct loop from the old `agent_core.py`
into neural_cloude's asyncio pipeline — specifically into the
`main_task_factory` shape `output_orchestrator.run_turn` expects, and
into `mid_response.StepReporter` for [response tengah].

`ReActLoop.run()` in the old codebase is a blocking call (synchronous
LLM client, no asyncio at all). This module does NOT change that — it
wraps the blocking call with `asyncio.to_thread` so it doesn't block the
event loop, and bridges its per-step progress across the thread boundary
using `loop.call_soon_threadsafe`, which is the only safe way to push
into an `asyncio.Queue` from a non-event-loop thread (the queue itself
is not thread-safe for direct `put()` calls from another thread).

──────────────────────────────────────────────────────────────────────
REQUIRED ONE-LINE PATCH to the real `agent_core.py`

`ReActLoop.run()` currently has no way to report progress externally.
Add an optional `on_step` callback, called once per completed tool
action — right where `tools_called.append(tool_name)` already happens:

    def run(self, trigger: str, on_step: Optional[Callable[[int], None]] = None) -> None:
        ...
        for step in range(self.MAX_STEPS):
            ...
            obs = self.registry.call(tool_name, tool_args)
            tools_called.append(tool_name)
            self.state.add_tool_call(tool_name)
            self.state.add_observation(f"{tool_name}: {obs}")
            if on_step:
                on_step(len(tools_called))          # <-- ADD THIS LINE
            ...

That's the only change needed in agent_core.py itself. `on_step` gets
called synchronously from whatever thread `react_loop.run()` is
executing on — this module handles getting that safely onto the event
loop from there.
──────────────────────────────────────────────────────────────────────
"""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional, Protocol

from .mid_response import StepReporter


class ReActLoopProtocol(Protocol):
    def run(self, trigger: str, on_step: Optional[Callable[[int], None]] = None) -> None:
        ...


async def run_react_and_build_context(
    react_loop: ReActLoopProtocol,
    trigger: str,
    build_context: Callable[[], str],
    reporter: Optional[StepReporter] = None,
) -> str:
    """Runs `react_loop.run(trigger, on_step=...)` in a worker thread (so
    the blocking sync LLM calls inside it don't stall the event loop),
    forwards each `on_step` call into `reporter` as it happens, and once
    the loop finishes, calls `build_context()` to produce the
    `context_and_directive` string `generate_soul_jp` needs.

    `build_context` is a plain sync callable — it typically just reads
    already-updated state (AgentState, UserMemory, ModelMemory) and
    formats it into the ID-language prompt. It's called only after the
    react loop is fully done, so all its side effects (mood/topic/memory
    updates from tool calls) have already landed.
    """
    loop = asyncio.get_event_loop()
    step_queue: "asyncio.Queue" = asyncio.Queue()

    def on_step(n: int) -> None:
        # Called from the worker thread — must NOT touch the queue
        # directly (asyncio.Queue isn't thread-safe). call_soon_threadsafe
        # is the correct way to hand off to the event loop from here.
        loop.call_soon_threadsafe(step_queue.put_nowait, n)

    async def pump_steps() -> None:
        while True:
            n = await step_queue.get()
            if n is None:
                return
            if reporter is not None:
                await reporter.report_step(n)

    pump_task = asyncio.create_task(pump_steps())
    try:
        await asyncio.to_thread(react_loop.run, trigger, on_step)
    finally:
        loop.call_soon_threadsafe(step_queue.put_nowait, None)
        await pump_task

    return build_context()


def make_main_task_factory(
    react_loop: ReActLoopProtocol,
    trigger: str,
    build_context: Callable[[], str],
    reporter: Optional[StepReporter] = None,
) -> Callable[[], Awaitable[str]]:
    """Convenience: produces a zero-arg async factory compatible with
    `output_orchestrator.run_turn`'s `main_task_factory` parameter."""

    async def factory() -> str:
        return await run_react_and_build_context(react_loop, trigger, build_context, reporter)

    return factory
