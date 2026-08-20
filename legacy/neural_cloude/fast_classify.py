"""Numeric multi-pass fast classifier (Pass A -> B -> C).

Each pass asks the LLM for a single constrained digit (or two) instead of
free-form text/JSON. Passes are sequential where they have a real
dependency (sub-intent needs to know the category; tool selection needs
to know the sub-intent), so this is not "fully parallel" — but the whole
chain is designed to land well under the 5s ceiling in practice (roughly
1-1.5s on a local 4B/8B model with short constrained outputs), leaving
generous headroom for cache misses, tool round-trips, etc.

Category 0 (chitchat) and categories 3-5 (command/emotional/spam) skip
sub-intent and tool selection entirely and go straight back — those
never needed [response tengah] in the first place.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .llm_client import LLMClient

CATEGORY_LABELS = {
    0: "chitchat",
    1: "tool_light",
    2: "tool_heavy",
    3: "command",
    4: "emotional",
    5: "spam",
}

# Only categories that actually route into tool territory need a
# sub-intent pass. Category 2's labels are deliberately distinct from
# "it's a tool" (that's already implied by being category 2) — each name
# describes *what kind* of multi-step/mutating work is needed, so the
# model has a real decision to make instead of restating the category.
SUBINTENT_LABELS = {
    1: {0: "profile", 1: "memory", 2: "stats", 3: "stream_state"},
    2: {0: "multi_lookup", 1: "mutate", 2: "admin", 3: "complex_task"},
}

# Few-shot anchors. Zero-shot category/subintent descriptions alone were
# not enough to pin down the boundary between "tool_light" (single read)
# and "tool_heavy" (multi-step/mutating) on a 4B/8B model in practice —
# concrete examples fixed this in testing far more than prompt wording
# tweaks did.
CATEGORY_PROMPT = """Kamu adalah classifier cepat untuk asisten AI karakter live streaming. Balas HANYA dengan satu digit angka (0-5), tanpa spasi, tanpa penjelasan.

Kategori:
0 = obrolan biasa/basa-basi/sapaan, TIDAK butuh data apapun
1 = butuh SATU kali baca data yang sudah ada (memory, profil, stats, info stream) — user cuma nanya, bukan minta diubah
2 = butuh BEBERAPA tool berurutan, reasoning panjang, coding, ATAU minta data diubah/disimpan (bukan cuma baca)
3 = perintah mengubah gaya bicara AI, atau admin action
4 = curhat/emosional, TIDAK perlu data eksternal
5 = pesan ITU SENDIRI tidak bermakna/berulang-ulang/spam (bukan pesan yang MEMBAHAS soal spam orang lain)

Contoh:
"halo kamu lagi apa" -> 0
"apa kabar hari ini" -> 0
"kamu masih inget aku suka kopi nggak?" -> 1
"stats aku udah berapa gift nih" -> 1
"info stream sekarang rame ga viewernya" -> 1
"besok jadwal stream jam berapa ya" -> 1
"cariin dulu terus bandingin sama minggu lalu, rangkum ya" -> 2
"tolong catat ya aku suka kucing" -> 2
"user itu spam banget dari tadi, tolong di-ban" -> 2
"mulai sekarang panggil aku kak" -> 3
"aku sedih banget hari ini" -> 4
"asdkjaskjd 1111" -> 5

Pesan user: "{message}"

Angka:"""

SUBINTENT_EXAMPLES = {
    1: [
        ('"kamu masih inget aku suka kopi nggak?"', 1),
        ('"nama aku siapa coba"', 0),
        ('"udah berapa gift yang aku kasih total"', 2),
        ('"viewer sekarang rame gak"', 3),
    ],
    2: [
        ('"cariin dulu terus bandingin sama minggu lalu, rangkum ya"', 0),
        ('"tolong catat ya aku suka kucing"', 1),
        ('"ban user itu dong, dia spam terus"', 2),
        ('"tolong bikinin kode buat itu"', 3),
    ],
}

SUBINTENT_PROMPT = """Kategori pesan ini sudah diketahui: {category_label}.
Balas HANYA dengan satu digit angka, tanpa spasi, tanpa penjelasan.

Sub-kategori:
{options}

Contoh:
{examples}

Pesan user: "{message}"

Angka:"""

TOOL_SELECT_PROMPT = """Pesan user butuh tool. Pilih tool paling relevan dari daftar berikut.
Balas HANYA dengan nomor 2 digit (contoh: 07), tanpa teks lain.

Daftar tool:
{tool_list}

Pesan user: "{message}"

Nomor:"""


@dataclass
class FastClassifyResult:
    category: int
    category_label: str
    subintent: Optional[int] = None
    subintent_label: Optional[str] = None
    tool_id: Optional[int] = None
    tool_name: Optional[str] = None
    needs_arg: bool = False
    raw_calls: int = 0


class ToolTable:
    """Loads compiled tool metadata (extends the old `tool_compiler.py`
    .bin output with a sequential `numeric_id`) and exposes numeric
    lookup, so Pass C's output maps straight to a tool without the model
    ever having to spell out a function name."""

    def __init__(self, tools: list[dict]):
        self._by_id = {t["numeric_id"]: t for t in tools}

    @classmethod
    def from_json(cls, path: str | Path) -> "ToolTable":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data)

    def get(self, tool_id: int) -> Optional[dict]:
        return self._by_id.get(tool_id)

    def prompt_listing(self) -> str:
        lines = [
            f"{t['numeric_id']:02d} = {t['name']}: {t.get('short_desc', '')}"
            for t in self._by_id.values()
        ]
        return "\n".join(lines)


def _digit(text: str) -> int:
    """Extract the first digit from a completion. Defensive against stray
    whitespace/punctuation even though `allowed_tokens` should already
    constrain this at generation time."""
    for ch in text.strip():
        if ch.isdigit():
            return int(ch)
    raise ValueError(f"No digit found in LLM output: {text!r}")


def _two_digit(text: str) -> int:
    digits = "".join(ch for ch in text.strip() if ch.isdigit())
    if not digits:
        raise ValueError(f"No digits found in LLM output: {text!r}")
    return int(digits[:2])


def classify_category(client: LLMClient, message: str) -> int:
    prompt = CATEGORY_PROMPT.format(message=message)
    out = client.complete(
        prompt,
        allowed_tokens=[str(d) for d in CATEGORY_LABELS],
        temperature=0.2,
        max_tokens=2,
    )
    return _digit(out)


def classify_subintent(client: LLMClient, message: str, category: int) -> Optional[int]:
    options = SUBINTENT_LABELS.get(category)
    if options is None:
        return None
    option_lines = "\n".join(f"{k} = {v}" for k, v in options.items())
    example_lines = "\n".join(
        f"{quoted} -> {label}" for quoted, label in SUBINTENT_EXAMPLES.get(category, [])
    )
    prompt = SUBINTENT_PROMPT.format(
        category_label=CATEGORY_LABELS[category],
        options=option_lines,
        examples=example_lines,
        message=message,
    )
    out = client.complete(
        prompt,
        allowed_tokens=[str(d) for d in options],
        temperature=0.2,
        max_tokens=2,
    )
    return _digit(out)


def select_tool(client: LLMClient, message: str, tool_table: ToolTable) -> int:
    prompt = TOOL_SELECT_PROMPT.format(tool_list=tool_table.prompt_listing(), message=message)
    out = client.complete(prompt, temperature=0.2, max_tokens=3)
    return _two_digit(out)


def run_fast_classify(
    client: LLMClient,
    message: str,
    tool_table: Optional[ToolTable] = None,
) -> FastClassifyResult:
    calls = 0

    category = classify_category(client, message)
    calls += 1
    result = FastClassifyResult(category=category, category_label=CATEGORY_LABELS[category])

    if category == 0 or category >= 3:
        result.raw_calls = calls
        return result

    subintent = classify_subintent(client, message, category)
    calls += 1
    result.subintent = subintent
    if subintent is not None:
        result.subintent_label = SUBINTENT_LABELS[category].get(subintent)

    if tool_table is not None:
        tool_id = select_tool(client, message, tool_table)
        calls += 1
        tool_meta = tool_table.get(tool_id)
        if tool_meta:
            result.tool_id = tool_id
            result.tool_name = tool_meta["name"]
            result.needs_arg = bool(tool_meta.get("args_schema"))

    result.raw_calls = calls
    return result
