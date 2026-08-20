"""Abstraction over the LLM backend used for the fast-classify chain.

Kept intentionally tiny: fast-lane calls only ever need a handful of
constrained tokens back (a digit or two), never free-form text. Keeping
the interface minimal also makes it trivial to swap in a grammar-capable
backend later without touching call sites.
"""
from __future__ import annotations

import time
from typing import Optional, Protocol


class LLMClient(Protocol):
    def complete(
        self,
        prompt: str,
        *,
        allowed_tokens: Optional[list[str]] = None,
        temperature: float = 0.2,
        max_tokens: int = 4,
    ) -> str:
        """Return raw completion text.

        Implementations should apply grammar / logit-bias constraints
        when `allowed_tokens` is given, so the model can only emit one
        of those tokens (this is what gets fast-classify down to
        sub-second latency in practice — the model has nothing to
        decide except *which* of N tokens, not how to spell a response).
        """
        ...


class OpenAICompatClient:
    """Real client for a local OpenAI-compatible endpoint (LM Studio,
    llama.cpp server, etc).

    Uses grammar-constrained decoding when `allowed_tokens` is passed.
    llama.cpp-family servers accept a GBNF `grammar` field in the request
    body; if your backend doesn't support it, this degrades gracefully to
    a strict prompt + low max_tokens (still fast, just not *guaranteed*
    single-token).
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "lm-studio",
        timeout: float = 3.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def complete(
        self,
        prompt: str,
        *,
        allowed_tokens: Optional[list[str]] = None,
        temperature: float = 0.2,
        max_tokens: int = 4,
    ) -> str:
        import httpx

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if allowed_tokens:
            payload["grammar"] = _closed_set_grammar(allowed_tokens)

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    async def stream_complete(self, prompt: str, *, temperature: float = 0.7, max_tokens: int = 512):
        """Async-generator streaming completion for the soul-generation
        pass (JP-first). Parses an OpenAI-compatible SSE stream
        (`data: {...}` lines, terminated by `data: [DONE]`), yielding
        each delta's text content as it arrives — this is what lets
        `text_segmenter.segment_sentences` start producing complete
        sentences before the model has finished the whole reply."""
        import json

        import httpx

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[len("data:") :].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    choices = data.get("choices") or [{}]
                    content = (choices[0].get("delta") or {}).get("content")
                    if content:
                        yield content


def _closed_set_grammar(allowed_tokens: list[str]) -> str:
    """Minimal GBNF grammar restricting output to one of `allowed_tokens`."""
    alt = " | ".join(f'"{t}"' for t in allowed_tokens)
    return f"root ::= ({alt})"


class FakeLLMClient:
    """Deterministic stand-in for tests. Feed it a queue of canned answers,
    consumed in call order. Records every call for assertions."""

    def __init__(self, responses: list[str], latency_ms: float = 0.0):
        self._responses = list(responses)
        self.latency_ms = latency_ms
        self.calls: list[dict] = []

    def complete(
        self,
        prompt: str,
        *,
        allowed_tokens: Optional[list[str]] = None,
        temperature: float = 0.2,
        max_tokens: int = 4,
    ) -> str:
        self.calls.append(
            {
                "prompt": prompt,
                "allowed_tokens": allowed_tokens,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        if self.latency_ms:
            time.sleep(self.latency_ms / 1000)
        if not self._responses:
            raise RuntimeError("FakeLLMClient exhausted its response queue")
        return self._responses.pop(0)


class FakeStreamingLLMClient:
    """Deterministic stand-in for streaming soul-generation tests. Yields
    a fixed sequence of raw text chunks, simulating token-by-token
    output — deliberately including cases where sentence-ending
    punctuation lands mid-chunk or split across chunks, since that's
    what the real segmenter has to handle."""

    def __init__(self, chunks: list[str], chunk_delay_ms: float = 0.0):
        self.chunks = list(chunks)
        self.chunk_delay_ms = chunk_delay_ms
        self.prompts: list[str] = []

    async def stream_complete(self, prompt: str, *, temperature: float = 0.7, max_tokens: int = 512):
        import asyncio

        self.prompts.append(prompt)
        for chunk in self.chunks:
            if self.chunk_delay_ms:
                await asyncio.sleep(self.chunk_delay_ms / 1000)
            yield chunk
