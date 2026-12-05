# AGENTS.md — Chinese Video Translator

Read this first every session. Full detail lives in `docs/`.

## What we build
Local-first Windows web app: Chinese video -> Vietnamese subtitles. Preserve original audio (no dubbing). Two separate tracks: `dialogue` (ASR) and `on_screen_text` (OCR). Edit in a subtitle editor. Export SRT, ASS, MP4 (hard or soft-mux). Long videos (2h+) must work.

## Output rule
Output aspect ratio/orientation always equals the source. Never crop, reframe, letterbox or pad. Primary deliverable: hard-sub MP4 for manual posting. The app never uploads, downloads from URLs, or auto-removes watermarks.

## Series and clips rule
A project has one or more episodes; each episode has its own 0-based ms timeline. Default output is many short clips. Auto-split only proposes; the user approves; only approved clips are exported. A clip never cuts through a subtitle entry or crosses an episode. Create the episode/clip structures in Phase 1 migrations.

## Working in Antigravity
- Rules live in `.agents/rules/` (flat folder, frontmatter with a valid `trigger` required) and skills in `.agents/skills/<name>/SKILL.md`.
- Use the skills `phase-kickoff` at the start and `phase-gate-report` at the end of every phase. Use `run-platform-spikes`, `add-alembic-migration`, `verify-export-output`, `generate-test-fixtures` when the task matches.
- Produce an Implementation Plan artifact and wait for approval before large changes or installing system software.
- Talk to the user in Vietnamese, concise, with tables for lists and reports. Write code, comments, commit messages and docs in English.
- Never request Turbo/unrestricted permissions yourself; ask the user to approve out-of-sandbox actions.

## Session start checklist
1. Read `docs/PROGRESS.md` and the current `docs/phases/phase-N.md`.
2. Read `docs/DECISIONS.md` (do not re-decide closed items; ask about OPEN ones).
3. Skim `docs/MASTER_PROMPT.md` (rules) and the doc for the area you touch.

## Session end checklist
1. Run lint, type check, tests for what you changed. Report exact commands and results.
2. Update `docs/PROGRESS.md` (done / in progress / blockers / next).
3. Update `docs/DECISIONS.md` if anything was decided.
4. Stop at the phase gate. Do not start the next phase without the user's go-ahead.

## Hard rules
- Never claim something works unless you ran it.
- Time unit: integer milliseconds (`_ms`) everywhere. Use frame PTS, not frame index.
- Source video is immutable. Never overwrite it.
- HTTP handlers enqueue; workers do long work. No ASR/OCR/render in a request.
- Job dispatch only through `ExecutionBackend` (Celery is an adapter, not a dependency of the domain).
- ASR, OCR, local translation use separate Python envs unless a spike proves otherwise.
- FFmpeg: argument arrays only, never shell strings; use the shared path-escape helper.
- Treat paths as Unicode with spaces (Vietnamese, Chinese). Test them.
- API: `/api/v1`, per-launch token + Origin/Host check, no absolute paths in responses, no secrets to frontend.
- Manual edits are protected. Retranslation creates a new version or needs explicit overwrite.
- Do not auto-remove hardcoded Chinese text. Only: keep / cover_region / disable_embedded.
- Strict TypeScript, no `any`. Python type hints. Alembic for every schema change.
- UI: Vietnamese default + English via i18n; light and dark themes.
- Do not invent product decisions. Ask when blocked, record assumptions in `docs/DECISIONS.md`.

## Commands (fill in as Phase 1 creates them)
- Start infra: `docker compose up -d`
- Migrations: `uv --directory services/api run alembic upgrade head`
- API: `uv --directory services/api run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`
- Workers: `uv --directory workers/video_worker run celery -A video_worker.celery_app worker --pool=solo --loglevel=INFO -Q media`
- Web: `npm --prefix apps/web run dev`
- Lint/type/test: `uv --directory services/api run ruff check .`, `uv --directory services/api run mypy app`, `uv --directory services/api run pytest -v`, `npm --prefix apps/web run typecheck`, `npm --prefix apps/web run lint`, `npm --prefix apps/web run test`
