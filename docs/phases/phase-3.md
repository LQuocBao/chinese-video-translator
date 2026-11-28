# Phase 3 — OCR and fusion
- [ ] Frame sampling by PTS; ROI (full/bottom/custom); profiles.
- [ ] PaddleOCR provider in its own venv; `ocr_observations`.
- [ ] Temporal grouping to display events; watermark/logo separation.
- [ ] Separate `on_screen_text` track; imported subtitle track support.
- [ ] Fusion duplicate suggestions (non-destructive).
Gate: OCR entries have time/box/confidence; repeats grouped; tracks stay separate; fusion keeps all source records.
