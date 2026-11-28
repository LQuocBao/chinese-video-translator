---
name: add-alembic-migration
description: Adds or changes database schema with an Alembic migration for the Chinese Video Translator. Use whenever models or tables change.
---

# Add an Alembic migration

1. Change the SQLAlchemy models first, following `docs/DATABASE_SCHEMA.md` (UUID keys, `_ms` BIGINT times, JSON variant for JSONB).
2. Generate a revision with autogenerate, then read it carefully. Remove accidental drops. Add indexes and constraints deliberately.
3. For data changes write an explicit data migration; never drop user data silently.
4. Run upgrade on a clean database and on a database with sample data; run downgrade where supported.
5. Add or update tests (constraints such as `end_ms > start_ms`, unique keys, cascades).
6. Update `docs/DATABASE_SCHEMA.md` if the design changed. Never edit a migration that was already applied; add a new one.
