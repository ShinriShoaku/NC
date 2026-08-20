# NC — Architecture Redesign & Refactor Blueprint

> **Dokumen ini adalah source of truth untuk redesign NC.**
>
> Tujuan utama: menyederhanakan arsitektur, menghapus technical debt, memisahkan tanggung jawab antar-modul, menstandarkan sistem karakter, serta membuat proses update/refactor lebih aman dan mudah.

---

## 0. Status Dokumen

| Item | Status |
|---|---|
| Architecture direction | ✅ Ditentukan |
| Folder structure | ✅ Ditentukan |
| AI pipeline | ✅ Ditentukan |
| Character architecture | ✅ Ditentukan |
| Memory architecture | ✅ Ditentukan |
| Tool architecture | ✅ Ditentukan |
| Banter architecture | ✅ Ditentukan |
| Output / Live2D boundary | ✅ Ditentukan |
| Legacy migration | 🟡 Bertahap |
| Full implementation | ⬜ Belum dilakukan |

### Prinsip utama

1. **Satu tanggung jawab per modul.**
2. **Tidak ada God Object.**
3. **Character data ≠ system logic.**
4. **Chat, banter, event, dan command memiliki entry point berbeda.**
5. **LLM tidak boleh mengetahui detail implementasi Live2D/TTS/playback.**
6. **Storage memory harus memiliki satu kontrak yang jelas.**
7. **Legacy code hanya boleh hidup selama migration.**
8. **Jangan menambah fitur baru ke arsitektur lama.**
9. **Semua dependency antarmodul harus satu arah dan jelas.**
10. **Setiap modul harus bisa diuji secara independen.**

---

# 1. Masalah Arsitektur Saat Ini

## 1.1 `main.py` terlalu besar

`main.py` menjadi pusat untuk terlalu banyak hal:

- configuration
- LLM client
- conversation state
- history
- memory
- prompt generation
- character state
- tool routing
- banter
- opening
- closing
- animation
- translation
- debugging
- CLI/runtime

### Target

`main.py` hanya menjadi bootstrap.

Contoh target:

```python
from app import Application

if __name__ == "__main__":
    Application().run()
```

Tidak boleh ada business logic besar di `main.py`.

---

# 2. Target Architecture

```text
                           ┌─────────────────────┐
                           │      EVENT BUS      │
                           └──────────┬──────────┘
                                      │
                   ┌──────────────────┼──────────────────┐
                   │                  │                  │
                   ▼                  ▼                  ▼
                CHAT                BANTER             EVENT
                   │                  │                  │
                   └──────────────────┼──────────────────┘
                                      ▼
                           ┌─────────────────────┐
                           │    INTENT ROUTER    │
                           └──────────┬──────────┘
                                      │
                     ┌────────────────┼────────────────┐
                     │                │                │
                     ▼                ▼                ▼
                  DIRECT             TOOL             AGENT
                   FLOW              FLOW              FLOW
                     │                │                │
                     └────────────────┼────────────────┘
                                      ▼
                           ┌─────────────────────┐
                           │    CONTEXT ENGINE   │
                           └──────────┬──────────┘
                                      │
                                      ▼
                           ┌─────────────────────┐
                           │   PERSONA ENGINE    │
                           └──────────┬──────────┘
                                      │
                                      ▼
                           ┌─────────────────────┐
                           │   RESPONSE ENGINE   │
                           └──────────┬──────────┘
                                      │
                          ┌───────────┴───────────┐
                          ▼                       ▼
                       TEXT                    PRESENTATION
                          │                       │
                          ▼                       ▼
                    TRANSLATOR                  LIVE2D
                          │
                          ▼
                         TTS
                          │
                          ▼
                      PLAYBACK
```

---

# 3. Target Folder Structure

```text
NC/
│
├── app.py
│
├── config/
│   ├── __init__.py
│   ├── settings.py
│   └── models.py
│
├── core/
│   ├── __init__.py
│   ├── runtime.py
│   ├── events.py
│   ├── pipeline.py
│   ├── result.py
│   └── errors.py
│
├── ai/
│   ├── __init__.py
│   ├── client.py
│   ├── router.py
│   ├── classifier.py
│   ├── generator.py
│   └── translator.py
│
├── character/
│   ├── __init__.py
│   ├── manager.py
│   ├── profile.py
│   ├── prompt.py
│   └── behavior.py
│
├── conversation/
│   ├── __init__.py
│   ├── session.py
│   ├── history.py
│   └── context.py
│
├── memory/
│   ├── __init__.py
│   ├── user.py
│   ├── character.py
│   ├── conversation.py
│   ├── session.py
│   └── reflection.py
│
├── tools/
│   ├── __init__.py
│   ├── registry.py
│   ├── definitions.py
│   ├── executor.py
│   │
│   ├── memory_tools.py
│   ├── user_tools.py
│   ├── stream_tools.py
│   ├── character_tools.py
│   └── admin_tools.py
│
├── agent/
│   ├── __init__.py
│   ├── state.py
│   ├── planner.py
│   └── runtime.py
│
├── banter/
│   ├── __init__.py
│   ├── manager.py
│   ├── story_arc.py
│   ├── generator.py
│   └── pool.py
│
├── output/
│   ├── __init__.py
│   ├── orchestrator.py
│   ├── presentation.py
│   └── queue.py
│
├── live/
│   ├── __init__.py
│   ├── server.py
│   ├── desktop.py
│   ├── live2d.py
│   ├── playback.py
│   └── tracker.py
│
├── data/
│   ├── ...
│
├── characters/
│   ├── kasumi/
│   │   ├── character.json
│   │   ├── banter.json
│   │   ├── scenarios.json
│   │   ├── assets.json
│   │   └── state/
│   │       └── memory.*
│   │
│   ├── alfa/
│   ├── mailin/
│   └── ...
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── CHARACTER_SYSTEM.md
│   ├── MEMORY_SYSTEM.md
│   ├── TOOL_SYSTEM.md
│   └── MIGRATION.md
│
└── README.md
```

---

# 4. Responsibility Matrix

| Module | Tanggung jawab | Tidak boleh menangani |
|---|---|---|
| `app.py` | Bootstrap application | Business logic |
| `core/` | lifecycle, event, pipeline contract | Persona detail |
| `ai/` | LLM, classification, generation, translation | Live2D |
| `character/` | persona dan behavior | Storage database |
| `conversation/` | current conversation | Global configuration |
| `memory/` | read/write memory | UI |
| `tools/` | tool registry/execution | Character prompt building |
| `agent/` | complex planning | Basic chat |
| `banter/` | proactive dialog | Tool execution |
| `output/` | response presentation/orchestration | Character data |
| `live/` | transport, Live2D, playback | LLM decisions |

---

# 5. Dependency Rules

## 5.1 Arah dependency

```text
app
 ↓
core
 ↓
feature modules
 ↓
adapters
```

Contoh:

```text
ai → character
ai → conversation
ai → memory

output → live

character → tidak boleh import live

live → tidak boleh import ai

memory → tidak boleh import UI/live

tools → boleh menggunakan memory/stream APIs,
        tetapi tidak boleh bergantung pada main.py
```

## 5.2 Rule penting

### Dilarang

```python
from main import ...
```

di module production.

### Dilarang

```python
character.py
    → import live2d_client
```

### Dilarang

```python
live2d_client.py
    → import Gemini client
```

### Diperbolehkan

```text
AI
 ↓
PresentationCommand
 ↓
Live2D adapter
```

---

# 6. AI Pipeline Baru

## 6.1 Entry point

Semua input masuk melalui event:

```python
Event(
    type="chat",
    source="tiktok",
    user_id="...",
    text="hai"
)
```

## 6.2 Routing

Classifier menentukan kategori:

```text
chat
tool_light
tool_heavy
command
emotional
spam
event
```

## 6.3 Routing policy

```text
CHAT
    → direct generation

TOOL_LIGHT
    → minimal tool lookup
    → generation

TOOL_HEAVY
    → planner/agent
    → tools
    → generation

COMMAND
    → command/tool executor

EMOTIONAL
    → context + persona
    → generation

SPAM
    → ignore / low-cost response

EVENT
    → event handler
```

## 6.4 Jangan gunakan ReAct untuk semua chat

### Salah

```text
"hai"
 ↓
ReAct
 ↓
tool planning
 ↓
tool evaluation
 ↓
LLM
```

### Benar

```text
"hai"
 ↓
classifier
 ↓
direct response
```

Agent hanya digunakan ketika memang diperlukan.

---

# 7. Context Engine

Context builder menjadi satu tempat untuk mengumpulkan:

```text
Character
+
Current mood
+
Conversation history
+
Relevant user memory
+
Relevant character memory
+
Current event
+
Tool results
+
Behavior modifiers
```

Output:

```python
Context(...)
```

Prompt generator menerima context ini.

### Jangan lakukan

Setiap file membuat prompt sendiri dengan potongan memory sendiri.

---

# 8. Character Architecture

## 8.1 Character JSON hanya menyimpan data persona

Karakter tidak boleh menyimpan seluruh business logic sistem.

Target schema:

```json
{
  "id": "kasumi",

  "identity": {
    "name": "Kasumi",
    "role": "elegant onee-san streamer",
    "description": "..."
  },

  "personality": {
    "traits": [
      "elegant",
      "calm",
      "observant",
      "intelligent"
    ],
    "secondary_traits": [
      "possessive",
      "protective",
      "playful"
    ]
  },

  "relationships": {
    "admin": "special",
    "viewer": "warm"
  },

  "speech": {
    "default_language": "id",
    "tone": "calm_elegant",
    "style": [
      "natural",
      "subtle",
      "playful"
    ]
  },

  "behavior": {
    "anger": "cold_precise",
    "sadness": "quiet",
    "jealousy": "subtle_possessive",
    "excitement": "warm"
  },

  "boundaries": {
    "never_break_character": true,
    "never_reveal_system": true,
    "never_claim_unconfirmed_memory": true
  }
}
```

## 8.2 Jangan simpan system logic di character JSON

Hindari:

```text
task_system
cmd_interpret_system
identity_context_system
soul_final_system
agent_react_system
```

dalam bentuk prompt raksasa yang berbeda-beda antar karakter.

Sebagai gantinya:

```text
character data
        ↓
Persona Engine
        ↓
standard system policy
        ↓
character-specific modifiers
```

---

# 9. Persona Engine

Persona Engine menggabungkan:

```text
Base Persona
+
Mood
+
Relationship
+
Situation
+
Behavior Modifier
```

Contoh:

```text
Base:
elegant + calm

Mood:
amused

Relationship:
close

Situation:
user teasing

Modifier:
playful + possessive
```

Output behavior:

```text
elegant teasing
+
subtle possessiveness
```

Dengan cara ini satu karakter tidak perlu memiliki 5-10 system prompt besar untuk setiap kondisi.

---

# 10. Speech / Language Policy

Language policy harus dipisahkan dari persona.

### Urutan

```text
Persona
 ↓
native response
 ↓
translation policy
 ↓
target language
 ↓
TTS
```

Contoh:

```text
Character language:
Indonesian

TTS target:
Japanese

Translation:
Japanese translator
```

Jangan membuat personality prompt bergantung penuh pada bahasa output.

---

# 11. Prompt Architecture

Prompt akhir harus dibangun dari komponen:

```text
[GLOBAL POLICY]
[CHARACTER PROFILE]
[BEHAVIOR STATE]
[RELATIONSHIP]
[MEMORY CONTEXT]
[CONVERSATION CONTEXT]
[CURRENT EVENT]
[OUTPUT RULES]
[USER INPUT]
```

### Global policy

Berlaku untuk semua karakter.

### Character profile

Berisi identitas dan sifat karakter.

### Behavior state

Berisi mood dan modifiers saat ini.

### Relationship

Berisi hubungan karakter dengan user.

### Memory

Hanya memory yang relevan.

### Output rules

Format output, bahasa, panjang, dsb.

---

# 12. Memory Architecture

Gunakan hanya empat kategori utama.

## 12.1 Conversation Memory

Isi:

```text
recent conversation
recent messages
current topic
```

Lifetime:

```text
short
```

---

## 12.2 User Memory

Contoh:

```text
username
preferences
known habits
important facts
scheduled events
```

Lifetime:

```text
persistent
```

---

## 12.3 Character Memory

Contoh:

```text
character preferences
relationship events
important user interactions
story progression
character state
```

Lifetime:

```text
persistent
```

---

## 12.4 Session State

Contoh:

```text
current mood
current topic
live status
current banter arc
current output queue
```

Lifetime:

```text
runtime/session
```

---

# 13. Reflection System

Reflection bukan kategori memory tambahan.

Reflection adalah proses:

```text
conversation
 ↓
reflection
 ↓
candidate memory
 ↓
validation
 ↓
persist
```

Contoh:

```text
User:
"Aku suka kopi."

Reflection:

type = user.preference
key = favorite_drink
value = coffee
confidence = high
```

Simpan hanya informasi yang memang layak dipersist.

---

# 14. Tool Architecture

## 14.1 Registry

Tool registry hanya mengetahui metadata:

```python
ToolDefinition(
    name="get_weather",
    domain="utility",
    description="...",
    schema={...}
)
```

## 14.2 Executor

Executor menjalankan tool.

```text
Agent / Router
 ↓
Tool Registry
 ↓
Tool Executor
 ↓
Tool Result
```

## 14.3 Domain

Pisahkan tool:

```text
memory_tools
user_tools
stream_tools
character_tools
admin_tools
```

---

# 15. Agent Architecture

Agent tidak lagi menjadi default path.

Gunakan hanya untuk task kompleks.

```text
Agent
├── state.py
├── planner.py
└── runtime.py
```

Flow:

```text
complex request
 ↓
planner
 ↓
tool calls
 ↓
results
 ↓
final response
```

Jangan:

```text
every chat
 ↓
agent
```

---

# 16. Banter Architecture

Banter harus menjadi proactive system.

```text
Banter Manager
 ↓
Story Arc
 ↓
Generator
 ↓
Banter Pool
 ↓
Output Orchestrator
```

## Story Arc

```text
topic
 ↓
opening
 ↓
middle
 ↓
continuation
 ↓
closing
```

## Banter tidak boleh

- memodifikasi tool registry
- menangani Live2D langsung
- mengetahui detail TTS implementation
- bergantung ke `main.py`

---

# 17. Output Architecture

Output layer bertugas mengubah response AI menjadi presentation-ready result.

```text
Response
 ↓
Output Orchestrator
 ↓
PresentationCommand
```

Contoh:

```json
{
  "text": "Hmm... begitu ya.",
  "emotion": "amused",
  "motion": "smile",
  "priority": "normal"
}
```

Kemudian:

```text
PresentationCommand
 ├── text renderer
 ├── translator
 ├── TTS
 └── Live2D
```

---

# 18. Live2D Boundary

Live2D hanya menerima instruction presentasi.

Contoh:

```python
PresentationCommand(
    emotion="happy",
    motion="smile",
    expression="soft",
)
```

Live2D tidak boleh mengetahui:

- prompt
- memory
- Gemini
- classifier
- tool logic
- banter logic

---

# 19. TTS Boundary

TTS menerima text target.

```text
Response
 ↓
Translation
 ↓
TTS Adapter
 ↓
Audio
```

TTS adapter harus memiliki kontrak sederhana:

```python
audio = tts.speak(
    text=text,
    voice=voice,
    speed=speed
)
```

Implementasi provider boleh diganti tanpa mengubah AI pipeline.

---

# 20. Playback Boundary

Playback menerima audio.

```text
TTS
 ↓
audio buffer / file
 ↓
Playback
```

Playback tidak boleh membuat keputusan tentang personality.

---

# 21. Legacy Migration

## 21.1 Legacy files yang perlu dipensiunkan

Contoh kategori:

```text
neural_cloude/legacy_full_generate.py
neural_cloude/legacy_tools.py
neural_cloude/legacy_tts.py
neural_cloude/legacy_wiring.py
```

Jangan hapus langsung.

Urutan:

```text
legacy
 ↓
adapter
 ↓
new implementation
 ↓
tests
 ↓
remove legacy
```

---

# 22. `main.py` Migration

## Stage 1

`main.py` tetap menjadi entrypoint.

Tetapi setiap business logic baru harus pindah ke module baru.

## Stage 2

Pindahkan fungsi berdasarkan domain:

```text
LLM
 → ai/

Character
 → character/

Memory
 → memory/

Banter
 → banter/

Output
 → output/

Live2D
 → live/
```

## Stage 3

`main.py` menjadi:

```python
from app import Application

Application().run()
```

---

# 23. Data Migration

Target character data:

```text
characters/
└── kasumi/
    ├── character.json
    ├── banter.json
    ├── scenarios.json
    ├── assets.json
    └── state/
        └── memory.*
```

Hindari berbagai storage legacy dengan nama berbeda seperti:

```text
character_memory.bin
kasumi.memory.json
alfa.memory.json
memory/user_local.json
```

satu storage contract harus ditentukan.

---

# 24. Testing Strategy

## Unit tests

Test:

- classifier
- prompt builder
- persona engine
- memory read/write
- tool registry
- banter story arc
- output orchestrator

## Integration tests

Test:

```text
chat → response
chat → tool → response
banter → output
response → translation → tts
presentation → live2d
```

## Regression tests

Simpan input-output penting:

```text
fixtures/
├── chat/
├── tools/
├── characters/
└── banter/
```

Setiap refactor tidak boleh merusak behavior yang sudah disepakati.

---

# 25. Definition of Done

Refactor dianggap selesai jika:

- [ ] `main.py` tidak lagi menjadi God Object
- [ ] tidak ada module production yang import `main.py`
- [ ] character JSON tidak lagi berisi business logic
- [ ] prompt dibangun oleh Persona/Prompt Engine
- [ ] classifier menjadi front door
- [ ] basic chat tidak menjalankan ReAct
- [ ] memory memiliki storage contract tunggal
- [ ] tool registry dan executor terpisah
- [ ] banter memiliki pipeline sendiri
- [ ] Live2D tidak bergantung pada AI
- [ ] TTS adalah adapter
- [ ] playback adalah adapter
- [ ] legacy modules sudah tidak dipanggil
- [ ] unit tests untuk core components tersedia
- [ ] architecture documentation diperbarui

---

# 26. Rules Saat Menambahkan Fitur Baru

Sebelum membuat file baru, jawab:

### 1. Fitur ini termasuk domain apa?

```text
AI
Character
Conversation
Memory
Tools
Agent
Banter
Output
Live
```

### 2. Apakah fitur ini benar-benar membutuhkan module baru?

Jangan membuat:

```text
helper2.py
helper_new.py
manager_new.py
```

jika tanggung jawabnya masih bisa berada di domain yang benar.

### 3. Apakah fitur ini bisa dibuat sebagai adapter?

Contoh:

```text
new TTS provider
→ TTS Adapter
```

bukan mengubah seluruh AI pipeline.

### 4. Apakah fitur ini mencampurkan data dengan logic?

Jika iya, pisahkan.

---

# 27. Anti-Pattern yang Harus Dihindari

## God Object

```python
class Everything:
    ...
```

## Prompt duplication

```text
Kasumi prompt
Alfa prompt
Mailin prompt
Ayumi prompt
```

masing-masing mengimplementasikan system rules sendiri.

## Cross-domain import

```text
AI → Live2D implementation
Memory → UI
Live2D → Gemini
```

## Legacy alias permanen

```text
new function
old function
compatibility function
legacy function
```

tanpa tanggal/target removal.

## Multi-storage

Satu informasi disimpan di banyak mekanisme tanpa ownership yang jelas.

---

# 28. Design Principle untuk Karakter

Karakter harus dibaca seperti:

```text
"Siapa karakter ini?"
```

bukan:

```text
"Bagaimana seluruh program bekerja?"
```

Character config boleh menjelaskan:

- identity
- personality
- relationships
- speech
- preferences
- behavior
- boundaries

Character config tidak seharusnya menjelaskan:

- bagaimana tool dipanggil
- bagaimana TTS bekerja
- bagaimana Live2D bekerja
- bagaimana memory database bekerja
- bagaimana router bekerja

---

# 29. Design Principle untuk AI

AI engine harus generik.

```text
AI Engine
   +
Character Profile
   +
Context
   =
Character-specific response
```

Dengan demikian:

```text
Kasumi
Alfa
Mailin
Ayumi
Klukai
```

semua bisa menggunakan engine yang sama.

---

# 30. Target Final

Arsitektur akhir yang diinginkan:

```text
                    ┌─────────────┐
                    │ Application │
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │   Runtime   │
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │ Event Router│
                    └──────┬──────┘
                           │
          ┌────────────────┼────────────────┐
          │                │                │
          ▼                ▼                ▼
        Chat             Banter           Event
          │                │                │
          └────────────────┼────────────────┘
                           ▼
                    ┌──────────────┐
                    │ AI Router    │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │ Context      │
                    │ Engine       │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │ Persona      │
                    │ Engine       │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │ Response     │
                    │ Engine       │
                    └──────┬───────┘
                           │
                 ┌─────────┴─────────┐
                 ▼                   ▼
             Translator         Presentation
                 │                   │
                 ▼                   ▼
                TTS                Live2D
                 │                   │
                 └─────────┬─────────┘
                           ▼
                        Playback
```

---

# 31. Refactor Order yang Direkomendasikan

Jangan refactor berdasarkan nama file.

Refactor berdasarkan dependency.

Urutan:

```text
1. Freeze architecture
2. Define contracts/models
3. Character schema
4. Context engine
5. Persona engine
6. AI router/classifier
7. Response engine
8. Memory contract
9. Tool registry/executor
10. Agent
11. Banter
12. Output
13. Live adapters
14. Migrate main.py
15. Remove legacy
16. Tests
17. Documentation
```

---

# 32. Dokumen Pendamping yang Disarankan

Setelah file ini mulai diterapkan, pecah dokumentasi menjadi:

```text
docs/
├── ARCHITECTURE.md
├── CHARACTER_SYSTEM.md
├── MEMORY_SYSTEM.md
├── TOOL_SYSTEM.md
├── BANTER_SYSTEM.md
├── OUTPUT_PIPELINE.md
├── LIVE2D_INTERFACE.md
├── MIGRATION.md
└── DEVELOPMENT_RULES.md
```

Dokumen ini boleh menjadi master blueprint.

---

# 33. Checklist Harian Saat Refactor

- [ ] Tidak menambah business logic ke `main.py`
- [ ] Tidak membuat duplicate prompt
- [ ] Tidak membuat storage memory baru tanpa alasan
- [ ] Tidak menambahkan dependency cross-domain
- [ ] Setiap file baru punya satu tanggung jawab
- [ ] Setiap fitur baru punya domain yang jelas
- [ ] Legacy code tidak dipakai untuk fitur baru
- [ ] Perubahan besar memiliki regression test
- [ ] Dokumentasi arsitektur ikut diperbarui

---

# 34. Kesimpulan

NC sebaiknya diperlakukan sebagai **platform runtime karakter AI**, bukan kumpulan script yang saling terhubung.

Model mental yang benar:

```text
Character = Data + Personality
AI = Reasoning / Generation
Memory = Context Persistence
Tools = Capabilities
Banter = Proactive Conversation
Output = Presentation
Live = Adapters
Core = Runtime / Orchestration
```

Setiap domain memiliki batas sendiri.

Tujuan akhir bukan sekadar:

> "kode menjadi lebih sedikit"

tetapi:

> **kode menjadi lebih mudah dipahami, diuji, diganti, dan dikembangkan tanpa membuat sistem lama ikut rusak.**

---

## Change Log

### 2026-08-18
- Initial architecture blueprint dibuat.
- Target architecture ditentukan.
- Character, AI, memory, tools, agent, banter, output, dan live boundary ditetapkan.
- Legacy migration strategy ditetapkan.
