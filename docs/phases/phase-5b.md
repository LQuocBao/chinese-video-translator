# Phase 5B — Publishing workflow
- [ ] Ask the user D-017 (target platforms) before platform-specific presets.
- [ ] `clips` model, API and UI (in/out marks, reorder).
- [ ] Batch export with per-clip jobs and aggregate status; subtitle re-basing and partial-overlap trimming.
- [ ] `export_presets` and `style_presets` (data-driven, built-ins read-only); record source and verification date for platform numbers.
- [ ] Display-geometry handling: rotation, SAR, PlayRes from display dimensions; output aspect equals source (`ORIENTATION_MISMATCH` guard).
- [ ] Orientation-aware subtitle sizing/margins; safe-zone guide overlay (user-adjustable).
- [ ] Pre-publish validation gate with acknowledgements.
- [ ] cover_region: solid/blur/brand strip, multiple regions, time ranges.
- [ ] Post metadata suggestions and editing; rights note on projects.
- [ ] Tests from TESTING_STRATEGY section 7 pass.
Gate: landscape, portrait, square and rotation-metadata fixtures export correctly with burned-in Vietnamese subtitles, audio preserved, A/V sync within tolerance; batch export works; unresolved flags block export.
