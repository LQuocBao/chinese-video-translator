---
trigger: model_decision
description: "Apply when creating or changing database models, Alembic migrations, or SQL schema."
---

# Database rules
- All schema changes go through Alembic. Never use `create_all` for real schema management. Never edit a migration that has already been applied.
- UUID primary keys, UTC audit timestamps, BIGINT milliseconds (`_ms`) for media time.
- JSON columns: `JSON().with_variant(JSONB, "postgresql")`. Avoid PostgreSQL-only features beyond JSONB (keep a SQLite fallback possible).
- Episodes, clips and series columns exist from the Phase 1 migrations (see `docs/DATABASE_SCHEMA.md` sections 5 to 7).
- Never silently drop user data. Use transactions for editor mutations and version creation.
- Increment `subtitle_entries.version` on every mutation; honor `If-Match` in the API.
- Follow the skill `add-alembic-migration` when adding a migration.
