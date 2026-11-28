# Phase 6 — Long-video hardening and packaging
- [ ] 2-4 hour (or synthetic equivalent) test; measure RAM, VRAM, time per stage.
- [ ] Decide D-013 (single vs segmented render).
- [ ] CPU fallback and GPU memory limits verified.
- [ ] Crash/restart recovery across ASR, OCR, translation, export.
- [ ] Cleanup policy; disk-full behavior.
- [ ] Tauri feasibility spike (consider SQLite/DB-queue fallback); cloud design and security review; FFmpeg licensing notes.
Gate: documented measurements, recovery works, no source corruption, limitations listed.
