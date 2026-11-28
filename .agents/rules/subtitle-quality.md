---
trigger: model_decision
description: "Apply when writing code or prompts that produce, wrap, validate, translate, or style Vietnamese subtitles, or compute subtitle quality flags."
---

# Subtitle quality rules
These limits are configurable starting defaults, not fixed truths. Violations produce flags; never truncate text silently.

@[Subtitle style rules](../../docs/SUBTITLE_STYLE_RULES.md)

Also: preserve original recognized text; manual edits are protected; retranslation creates a new version or needs explicit overwrite; keep names consistent through the glossary and the character name convention.
