---
name: run-platform-spikes
description: Runs and records the Phase 0 platform spikes S1 to S5 (queue on Windows, CUDA environments, Unicode paths and FFmpeg filters, proxy playback and subtitle preview, VRAM benchmark). Use during Phase 0 or when a platform assumption needs re-verification.
---

# Run platform spikes

Source of truth: `docs/PLATFORM_RISKS_WINDOWS.md`. Run each spike on the real machine.

For each spike:
1. State the question and the exact test you will run. Ask the user before installing system-level software (drivers, CUDA, Docker).
2. Create isolated environments (separate virtual environments for ASR and OCR). Record versions: OS, Python, GPU driver, CUDA/cuDNN, package versions.
3. Run the test, capture commands and results. Prefer small synthetic inputs; do not use copyrighted videos.
4. Record result and decision in `docs/PLATFORM_RISKS_WINDOWS.md` (Results section) and `docs/DECISIONS.md` (status, evidence).
5. If a spike fails, propose a fallback behind the existing interface (for example `ExecutionBackend`) and ask the user; do not switch stack silently.

Decision tree: if S1 fails, evaluate WSL2 worker or an alternative queue; if S2 shows library conflicts, keep separate environments; if S5 shows OOM, lower model size or compute type and force sequential GPU tasks.
