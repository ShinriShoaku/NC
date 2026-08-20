# NC — Arsitektur Baru (trimmed, hanya yang beneran jalan & teruji)

## Apa yang berubah dari versi sebelumnya

Versi sebelumnya bikin skeleton lengkap sesuai `docs/ARCHITECTURE.md`
(11 package: `ai/`, `agent/`, `banter/`, `tools/`, `conversation/`, dst) —
tapi cuma sebagian kecil yang benar-benar dipanggil oleh `app.py`. Sisanya
adalah scaffolding yang nggak pernah dieksekusi jalur aslinya, alias kode
mati yang menumpuk. Itu keluhan yang valid, jadi:

- **Dihapus**: `ai/`, `agent/`, `banter/`, `tools/`, `conversation/`,
  `character/prompt.py`, `character/behavior.py`, `character/profile.py`,
  `memory/reflection.py`, `memory/session.py`, `memory/conversation.py`,
  `output/queue.py`, `output/orchestrator.py`, `live/server.py`,
  `live/tracker.py`, `live/playback.py`, `core/pipeline.py`,
  `core/runtime.py`, `core/events.py`, `config/models.py` — semua ini
  **tidak pernah dipanggil** oleh jalur eksekusi asli (`app.py` →
  `live/desktop.py`), jadi bukan "arsitektur baru", cuma dekorasi.
- **Ditambah/diperbaiki**: Live2D + TTS sekarang beneran ke-connect di
  `--mode desktop` (sebelumnya `l2d=None`, jadi Live2D app kamu nggak
  pernah dapat sinyal apa-apa). Memory sekarang di-print eksplisit
  sebelum & sesudah tiap chat, biar kelihatan apa yang beneran
  tersimpan.

## Yang tersisa (dan kenapa masing-masing ada)

```
app.py                  # composition root — SEKARANG beneran wiring Live2D+TTS+memory log
main.py                 # bootstrap 5 baris

core/legacy_bridge.py   # satu-satunya pintu ke legacy/ (+ fix collision config/memory/main)
core/result.py          # PresentationCommand/PipelineResult — dipakai output/presentation.py
core/errors.py          # CharacterNotFoundError — dipakai character/manager.py

config/settings.py      # baca STORAGE_DIR/MEMORY_DIR dll dari legacy/config.py — dipakai app.py

character/manager.py    # load character.json — dipakai app.py

memory/contract.py      # kontrak dasar (dipakai memory/user.py)
memory/user.py          # dipakai app.py untuk _print_memory_snapshot()
memory/character.py     # facade character_memory.py (siap pakai, belum dipanggil app.py — lihat MIGRATION.md)

output/presentation.py  # ubah (segments, dominant) legacy -> PipelineResult — dipakai live/desktop.py

live/live2d.py           # connect ke Live2D websocket — SEKARANG dipanggil app.py
live/desktop.py          # wrap DesktopClient + full_generate wiring + speak() (TTS+lipsync)

legacy/                  # kode asli, UTUH, tidak diubah
tests/                    # 6 test, semua lulus, semua nge-test kode yang BENERAN dipakai di atas
docs/                      # ARCHITECTURE.md (dokumen aslimu), MIGRATION.md (status jujur per bagian)
```

Prinsipnya sekarang: **kalau nggak dipanggil `app.py`, nggak ada di
repo.** `memory/character.py` satu-satunya pengecualian (sengaja
disiapkan tapi belum dipanggil) — ditandai jelas di `docs/MIGRATION.md`.

## Cara test

```bash
pip install -r requirements.txt --break-system-packages

pytest tests/ -v          # 6 test, tidak butuh LLM/Live2D/TTS apapun

# Chat interaktif, dengan Live2D + TTS (default ON):
python3 main.py --mode desktop --character kasumi

# Text-only, kalau Live2D/TTS server belum nyala:
python3 main.py --mode desktop --character kasumi --no-voice
```

Pas jalan, kamu bakal lihat:
- `[AGENT] ...` — ini log tool call asli dari ReAct loop kode lamamu
  (set_expression, play_motion, set_mood, get_time_context, dst).
  Sudah ada dari awal, cuma sekarang jelas dilabelin apa itu.
- `[MEMORY:before]` / `[MEMORY:after]` — isi memory user (info, notes,
  romance points) sebelum & sesudah tiap chat, dari file
  `memory/<user_id>.json` yang beneran ke-load.
- `[NC] Connecting Live2D...` / `[NC] Checking TTS server...` — status
  koneksi ke app Live2D & server TTS kamu (localhost:9001 / :7861,
  sama seperti default `legacy/liveDesktop.py`). Kalau app Live2D kamu
  lagi jalan, sekarang beneran kekirim.

## `--mode server` (TikTok live) belum ada di build ini

Sebelumnya ada facade `live/server.py`, tapi itu belum pernah dites
sama sekali (nggak ada cara nge-test tanpa koneksi TikTok live beneran)
— jadi ikut dihapus daripada nyimpen kode yang cuma "kelihatan lengkap".
Untuk sekarang, pakai `legacy/liveServer.py` langsung
(`python3 legacy/liveServer.py`) — itu kode asli yang sudah terbukti
jalan. Migrasinya nanti nyusul setelah `--mode desktop` benar-benar
stabil.

## Known limitation

- 4 file yang sempat hilang di GitHub sudah lengkap lagi (commit
  `34dee0f`).
- Bug `full_generate` yang `None` dan collision nama modul
  `config`/`memory`/`main` sudah diperbaiki (lihat
  `tests/unit/test_legacy_namespace_collision.py`).
- 3 root cause di pipeline generate (history, tool result hallucinated,
  memory gak ketulis) sudah diperbaiki — lihat `docs/MIGRATION.md`.
- **BARU**: custom/MCP tools, tool cache (.bin), file logging, dan
  character_memory.bin sekarang semua disambung & teruji. Server mode
  (`--mode server`) sekarang **divalidasi end-to-end** lawan mock
  TikTok relay (`scripts/mock_tiktok_relay.py` + `tests/integration/test_live_server_mock.py`)
  — connect, terima event, dispatch, tracker update, semua terbukti
  jalan. Yang belum tervalidasi: kualitas chat/opening/closing dengan
  LLM ASLI + koneksi TikTok live ASLI (keduanya butuh sistem kamu,
  gak ada di sandbox ini). Detail di `docs/MIGRATION.md`.
- Reflection pass + tool cache nambah sedikit overhead (1 LLM call
  ekstra untuk reflection; cache hit malah mempercepat). Kalau kerasa
  ganggu, ada catatan cara matiin/tuning di `docs/MIGRATION.md`.
