---
trigger: model_decision
description: "Apply when working on ASR, OCR, local translation, worker environments, GPU usage, VRAM, or model downloads."
---

# AI worker and GPU rules
- ASR, OCR and local-translation workers use separate Python virtual environments and requirements files (CUDA/cuDNN conflicts). Do not merge them without a recorded spike result.
- Detect CUDA and available VRAM at runtime. Never hardcode a GPU model. Provide CPU fallback and clear diagnostics.
- One GPU-heavy task at a time by default, enforced by a shared semaphore/lock. Release model memory after use.
- Do not guess package versions or CUDA compatibility; verify from the installed environment or official documentation and record it in `docs/DECISIONS.md`.
- Do not claim word-level timestamps unless the chosen model and settings actually provide them.
- Never fake progress percentages; use indeterminate progress when unknown.
- Models download only through the model manager, never at API startup. Report blockers instead of silently substituting a different model.
