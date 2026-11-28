---
trigger: glob
globs: "*.ts, *.tsx"
description: "TypeScript and Next.js frontend conventions for the Chinese Video Translator."
---

# TypeScript rules
- Strict TypeScript. No `any`. Use generated API types from the OpenAPI contract; one central API client.
- No business logic in React components; put it in hooks/services.
- All UI strings go through i18n (Vietnamese default, English available). No hardcoded user-facing text.
- Light and dark themes must both work; do not rely on color alone for status.
- Use stable entity IDs (never array indexes) for edits. Virtualize long lists.
- Always handle loading, empty, error, reconnect and save states.
- Keyboard accessible controls. Run `tsc --noEmit`, `eslint`, `vitest` for what you changed and report exact results.
