# Phase 1 — Foundation
- [ ] Monorepo layout per SYSTEM_ARCHITECTURE; tooling (ruff, mypy, pytest, eslint, prettier, vitest, pre-commit, CI).
- [ ] Docker Compose for PostgreSQL and Redis; `.env.example`.
- [ ] FastAPI app: `/health`, `/system/capabilities`, token + Origin/Host middleware, error envelope, OpenAPI.
- [ ] Alembic migrations for initial entities (ms time unit, JSON variant, version/deleted_at columns).
- [ ] Storage adapter + configurable data root outside repo.
- [ ] `ExecutionBackend` interface and first adapter; worker health visible.
- [ ] Project CRUD (archive default).
- [ ] Next.js shell: i18n (vi/en), light/dark themes, project list/create.
- [ ] README with exact Windows run steps.
Gate (commands must pass): migrations run, tests green, app starts, project created/listed, API and worker health visible, token required.
- [ ] (v4) Migrations include `episodes`, `episode_id` columns, project `kind`, `clips` with series fields and `split_runs`, even if the features come later. Single-video projects automatically get one episode.
