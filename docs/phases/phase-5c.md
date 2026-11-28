# Phase 5C — Series workflow and auto-split
- [ ] Ask the user D-020 (min/target/max clip length, padding) and D-023 (part label wording, naming template).
- [ ] Series import: folder and single-file, natural order, manual reorder and relabel.
- [ ] Per-episode orchestration, queue, progress, pause/reorder; series status endpoint and screen.
- [ ] Boundary signals: utterance pauses, VAD silences, scene cuts (record detector name/version).
- [ ] Deterministic, versioned split algorithm; `split_runs` and per-cut rationale; flags for violations.
- [ ] Clips board, cut editing with snapping, per-clip review, approve and bulk approve.
- [ ] Part label and optional title card rendering; naming template; per-episode folders.
- [ ] Publishing manifest CSV/JSON.
- [ ] Tests from TESTING_STRATEGY section 8 pass, including the 20+ episode synthetic scale test.
Gate: proposals respect limits or are flagged; no cut through a subtitle entry unflagged; approved clips export with correct labels, subtitles, orientation and audio; manifest matches files; resume skips completed clips.
