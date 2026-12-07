# Decisions Log

Status: CLOSED = decided, do not change without user approval. OPEN = must be decided by the user (ask; do not pick silently). VERIFY = default chosen, must be confirmed by a spike or benchmark and recorded here.

| ID | Topic | Status | Decision / default | Evidence / owner |
|---|---|---|---|---|
| D-001 | Job queue on Windows | CLOSED | Celery `5.7.0` + Redis `7-alpine` via `ExecutionBackend` (`--pool=solo` for GPU workers, `--pool=threads` for I/O). Pin `packaging`; enforce timeouts and cooperative cancellation in app/subprocess code because Celery `time_limit` is not enforced on Windows. | Spike S1 (2026-11-30) |
| D-002 | Heavy stack (Docker, PostgreSQL, Redis) | CLOSED for v1 | Accepted for first release. Keep repositories + `ExecutionBackend` so SQLite + DB queue stays possible for Tauri later. JSONB via `JSON().with_variant(JSONB,"postgresql")`. | User |
| D-003 | Python environments | CLOSED | Separate venv per ASR (`Python 3.12`, `faster-whisper 1.2.1`, `av<16`), OCR (`Python 3.11`, `paddlepaddle-gpu 3.3.1`, `paddleocr 3.7.0`), and local-translation worker. Confirmed `protobuf`/`numpy`/`nvidia-cublas`/`nvidia-cudnn` conflicts. | Spike S2 (2026-11-30) |
| D-004 | Time unit | CLOSED | Integer milliseconds, `_ms` suffix, BIGINT. | Architecture |
| D-005 | Default translation provider (cloud) | CLOSED | Free-tier friendly cloud adapters: `Google Gemini` (default free tier, strong zh->vi) + `OpenAI-compatible` adapter supporting **Groq** (`https://api.groq.com/openai/v1`), OpenRouter, DeepSeek, and OpenAI via backend-only config. | User (2026-12-05) |
| D-006 | Preview rendering | CLOSED | Playback uses generated H.264/AAC `+faststart` proxy served with HTTP Range (`206`). Subtitle preview rendered from ASS via `jassub@2.5.38` (`jassub-worker-modern.wasm`), visually verified to match FFmpeg `libass` output on Vietnamese diacritics. | Spike S4 (2026-11-30) |
| D-007 | Local API security | CLOSED | Per-launch token + Origin/Host validation + loopback bind. | Architecture |
| D-008 | Undo/redo | CLOSED | Client operation stack replays inverse ops via API; server keeps entry versions. | Architecture |
| D-009 | Local translation model/runtime | CLOSED | Adapter for **Ollama** (OpenAI-compatible endpoint `http://127.0.0.1:11434/v1`, recommended model `qwen2.5:7b` for 6 GB VRAM, sequential behind GPU lock). Reports truthful `not_configured` / `unavailable` health status until Ollama is installed. | User (2026-12-05) |
| D-010 | Default Whisper model/compute type | CLOSED | Verified default for ~6 GB VRAM (RTX 4050): `medium` + `int8_float16` (`1115 MiB` peak VRAM, RTF `0.022`) with `GPU_CONCURRENCY_LIMIT=1`. Leaves >4.5 GB headroom for NVENC/OCR. | Spike S5 & Phase 6 (2026-12-07) |
| D-011 | UI language | CLOSED | Vietnamese default, English available. | User-facing |
| D-012 | Subtitle style defaults | CLOSED | Default `Noto Sans` (`4.8%` of `min(display_w, display_h)`), white `#FFFFFF` + black outline `2.2`, `margin_v=5.5%`; 4 built-in `style_presets` seeded and orientation-aware sizing verified across 16:9, 9:16, 1:1. | Phase 5B/6 (2026-12-07) |
| D-013 | Hard-sub export strategy for very long files | CLOSED | Hybrid threshold: single render for `< 60 min`, automatic segmented render (10-min chunks) + lossless FFmpeg concat with segment resume for `>= 60 min` (`segment_threshold_ms=3600000`). Measured 30s 1080p NVENC: 2.53s single vs 3.66s segmented, 2.86 MiB heap. | Phase 6 Benchmark (2026-12-07) |
| D-014 | Font set for Vietnamese ASS rendering | CLOSED | Bundled SIL Open Font License 1.1 (OFL) fonts: **Noto Sans** (primary) and **Be Vietnam Pro** (secondary), with full Vietnamese diacritic coverage verified for both `JASSUB` and `FFmpeg libass` via `fontsdir`. | User (2026-12-07) |
| D-020 | Short-clip duration range | CLOSED | Default: min 45s (45,000ms), target 75s (75,000ms), max 120s (120,000ms), padding 300ms. Configurable per project/split run. | User (2026-12-07) |
| D-021 | Timeline reference | CLOSED | Each episode has its own timeline starting at 0 ms. Earlier "project timeline" wording means the episode timeline. Clips never cross episodes in this release. | Architecture |
| D-022 | Auto-split authority | CLOSED | Proposals only; user reviews, adjusts and approves. Only approved clips are exported for publishing. | Product |
| D-023 | Part label wording and naming template | CLOSED | Default `part_label_template = "Phần {part}/{total}"`, `naming_template = "{series} - Tập {ep} - Phần {part}.mp4"`. Configurable per project. | User (2026-12-07) |
| D-024 | Series import shape | CLOSED | Support both a folder of episode files and a single long file. | User |
| D-025 | Coding tool and agent configuration | CLOSED | Development uses the Google Antigravity IDE. Rules in `AGENTS.md` + `.agents/rules/`, skills in `.agents/skills/`. User keeps permission preset at Default or Request Review (no Turbo). | User |
| D-016 | Orientation/framing | CLOSED | Output aspect ratio and orientation equal the source. No crop, reframe or pad. Resolution defaults to source; presets may cap it without changing aspect. | User |
| D-017 | Target social platforms for presets | CLOSED | User selected: Facebook Reels, TikTok, YouTube Shorts, Telegram, X (Twitter). Official specs verified 2026-12-07; seeded into `export_presets` with `source_note` and `verified_on`. Output still obeys D-016 (never crop/pad/reframe). | User |
| D-018 | Rights and sourcing | CLOSED | No URL downloading, no auto watermark removal, no auto-posting; per-project rights note only. | Product |
| D-019 | Primary output | CLOSED | Hard-sub MP4 with original audio is the primary deliverable; soft-mux/SRT/ASS secondary. | User |
| D-015 | Import of existing external subtitles | CLOSED | Supported as separate source track. | PRD v2 |

## Assumptions recorded by the product owner side
- Target machine: Windows laptop with an NVIDIA GPU of roughly 6 GB VRAM (assumed from the blueprint; the application must detect GPU/VRAM at runtime and never hardcode it).
- Personal use. No URL downloading from video platforms.

## Log
- 2026-11-30: Phase 0 spikes S1–S5 completed on Windows 11 + RTX 4050 (6 GB). Closed D-001 (Celery + Redis with Windows timeout caveat), confirmed D-003 (separate ASR/OCR venvs; `av<16` required for `faster-whisper 1.2.1`), confirmed D-006 (H.264/AAC proxy + `jassub 2.5.38` matches FFmpeg `libass` on Vietnamese diacritics), and recorded S5 VRAM baseline for D-010.
