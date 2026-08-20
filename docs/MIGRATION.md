# MIGRATION.md — status jujur, per bagian

## Update terbaru: 4 hal yang diminta setelah review kedua

| # | Diminta | Status | File | Verifikasi |
|---|---|---|---|---|
| 1 | Tool custom/MCP (`mcp_custom_tools.json`) disambung | ✅ | `neural_cloude/legacy_wiring.py` (`_register_custom_tool`) | `tests/integration/test_wiring_extras.py::test_custom_tools_registered_into_active_registry` |
| 2 | Cache (.bin) buat tool result, biar pertanyaan sama gak ulang proses | ✅ | `neural_cloude/tool_cache.py` (pickle, per-karakter, TTL 1 jam) | `tests/unit/test_tool_cache.py` (3 test: miss/hit, persist, expire) |
| 3 | File logging (log tersimpan, bukan cuma terminal) | ✅ | `core/logging_setup.py` | `tests/unit/test_logging_setup.py` |
| 4 | `character_memory.bin` disambung ke chat | ✅ | `neural_cloude/legacy_full_generate.py` (read: `[Character Memory]` block, write: interaction_count) | `tests/integration/test_wiring_extras.py::test_character_memory_write_increments_interaction_count` |
| 5 | Server mode (TikTok live) dimigrasi | ✅ **Divalidasi end-to-end lawan mock relay** | `live/server.py` + `scripts/mock_tiktok_relay.py` | `tests/integration/test_live_server_mock.py` — `LiveServer` asli connect ke mock WebSocket server, terima event join/follow/like/share/gift, ke-dispatch bener, tracker ke-update |

### Detail masing-masing

**1. Custom/MCP tools** — sebelumnya `mcp_custom_tools.json` cuma nyambung
ke pipeline lama (`main.py::full_generate`, gak dipakai `app.py`).
Sekarang setiap tool custom di file itu didaftarin sebagai `AgentTool`
asli ke `agent_core.ToolRegistry` yang aktif — otomatis muncul di log
`[AGENT]` yang sama kayak tool bawaan (set_expression dkk), dan LLM bisa
milih manggilnya. Edit `mcp_custom_tools.json` langsung buat nambah tool
baru (tipe `http` doang yang didukung untuk sekarang, warisan dari
`mcp_tools.py`).

**2. Tool cache** — `cache/tool_cache_<character_id>.bin`, key-nya pesan
yang dinormalisasi (lowercase, tanda baca dibuang). Kalau match dalam 1
jam terakhir, ReAct tool-loop (biasanya 2-3 LLM call: thought→tool→
thought→tool) di-skip total, langsung reuse observasi tool yang lama.
**Teks jawaban tetap di-generate ulang tiap kali** (biar gak kerasa
robotik ngulang persis), cuma bagian "mikir mau manggil tool apa" yang
dihemat. TTL 1 jam dipilih karena beberapa tool (get_time_context) hasil
nya basi kalau di-cache kelamaan — kalau mau diubah, parameter `ttl_s`
ada di constructor `ToolCache`.

**3. File logging** — `logs/nc_<timestamp>.log`, capture SEMUA output
termasuk print() dari kode lama (bukan cuma dari kode baru), auto-flush
tiap baris (supaya kalau proses crash mendadak, baris terakhir sebelum
crash tetap kesimpen — sempat ketemu bug dimana ini nggak ke-flush kalau
cuma andalin exit process normal, sekarang dipaksa flush tiap write).
Aktif otomatis, matiin dengan `--no-log-file`.

**4. character_memory.bin** — dulu file-nya ADA (di-load pas character
select) tapi gak pernah dibaca ke context ATAU ditulis ulang — statis
selamanya. Sekarang:
- **Read**: attributes/wants/custom_facts character masuk ke block
  `[Character Memory]` di prompt.
- **Write**: `interaction_count` nambah tiap turn + `last_message_from_user`
  ke-update, disimpan balik ke `.bin`. Ini sengaja simpel (gak nambah LLM
  call baru) — kalau mau character_memory nyimpen fakta hasil ekstraksi
  LLM yang lebih pintar (mirip reflection buat user_mem), itu langkah
  selanjutnya, belum dikerjain.

**5. Server mode** — `live/server.py` sekarang **divalidasi end-to-end**
pakai `scripts/mock_tiktok_relay.py` (mock WebSocket server yang niru
protokol relay app TikTok live kamu — event JSON: comment/like/follow/
gift/join/share/live_end). Test otomatis (`test_live_server_mock.py`)
membuktikan: `LiveServer` asli berhasil connect, terima event, dispatch
ke handler yang benar, dan tracker (`total_likes`, `total_shares`)
ke-update dengan benar.

**Yang TIDAK dites** (butuh LLM asli): `#op`/`#end` (opening/closing —
generate lewat LLM) dan chat comment biasa (juga generate) — itu udah
divalidasi terpisah lewat `test_full_generate_fixes.py` (LLM di-mock).
Kombinasi keduanya (server mode + LLM asli + TikTok live asli) tetap
cuma bisa kamu yang test, tapi sekarang confidence-nya jauh lebih
tinggi karena jalur WebSocket-nya sudah terbukti jalan.

**Cara kamu coba manual** (bukan cuma lewat pytest):
```bash
# Terminal 1:
python3 scripts/mock_tiktok_relay.py

# Terminal 2:
python3 main.py --mode server --character alfa
```
Mock relay bakal ngirim urutan event (join → #op → follow → like →
chat "halo, apa kabar?" → gift → share → #end) dengan jeda beberapa
detik. Ini juga bisa kamu edit (`DEFAULT_SCRIPT` di
`scripts/mock_tiktok_relay.py`) buat skenario test lain.

---

## Status sebelumnya (ringkas, gak berubah)

**Root cause yang udah diperbaiki** (lihat commit-commit sebelumnya):
history chat gak kebaca, tool result (get_time_context) di-hallucinate,
memory user gak ketulis konsisten — semua diperbaiki di
`neural_cloude/legacy_full_generate.py` + `character_prompt.py`, dan
divalidasi lewat `tests/integration/test_full_generate_fixes.py`.

**Yang beneran jalan & teruji**: load character.json, chat lewat ReAct
agent, tool calls (built-in + custom sekarang), Live2D+TTS connect,
memory user, chat history, character memory, tool cache, file logging.

**Yang masih belum divalidasi dengan sistem asli**: kualitas hasil chat
dengan LLM ASLI kamu (sandbox ini gak ada endpoint), dan server mode
dengan koneksi TikTok live asli.

## Prioritas selanjutnya

1. **Test dengan LLM + TikTok live asli** — semua fix di atas cuma
   divalidasi sampai batas "gak crash, wiring-nya bener secara teknis"
   pakai mock. Kualitas beneran cuma bisa dites di mesin kamu.
2. Kalau reflection/character_memory kerasa terlalu simpel atau kurang
   pas, prompt & logic-nya ada di `legacy_full_generate.py` — gampang
   di-tuning tanpa perlu ubah struktur lain.
3. Kalau tool cache ternyata bikin jawaban kerasa "gak nyambung" karena
   observasi lama dipake di konteks baru, turunin TTL atau matiin
   (`enable_tool_cache=False` di `build_full_generate_for`).
