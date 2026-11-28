# Platform Risks and Phase 0 Spikes

Run each spike on the real target machine. Record results (versions, commands, pass/fail, notes) below and in `docs/DECISIONS.md`. Do not guess package versions: verify from the installed environment or authoritative documentation.

## S1 — Queue on Windows
Question: does Celery + Redis run reliably as a native Windows worker (solo/threads pool), including cancel, timeout, restart and resume?
Test: enqueue a multi-step dummy job, kill the worker mid-job, restart, confirm idempotent resume and no duplicate rows; test revoke/cancel at a safe boundary.
Pass: all behaviors work. Fail: propose fallback (WSL2 worker, alternative queue, DB queue) behind `ExecutionBackend` and ask the user.

## S2 — CUDA and environments
Question: can faster-whisper (CTranslate2) and PaddleOCR each use the GPU on this machine, and do they need separate venvs?
Test: create separate venvs, record CUDA/cuDNN/driver versions, run a GPU transcribe and a GPU OCR on a sample, then try a shared env to confirm or deny conflicts.
Pass: both run on GPU in their own venv; report CPU fallback if not.

## S3 — Unicode paths and FFmpeg filters
Test with paths like `D:\Video Thử Nghiệm\视频 01.mp4`: ffprobe, audio extraction, frame extraction, OpenCV read via bytes decode, ASS burn-in with `fontsdir`, output rename.
Pass: all succeed; the shared escape helper has unit tests.

## S4 — Proxy playback and subtitle preview
Test: generate a proxy from MKV/HEVC/AVI samples; play in the browser with range requests; render ASS with Vietnamese diacritics via the chosen web renderer; compare against an FFmpeg-rendered frame.
Pass: playable, seekable, visually consistent.

## S5 — VRAM benchmark
Test: run ASR candidates for the detected VRAM class on a few minutes of speech, record peak VRAM, time, and quality sample (CER on a labeled clip if available). Also test whether ASR and OCR can overlap on GPU (default: no).
Pass: a recorded default model + compute type and concurrency policy.

## Results
(Append per spike: date, machine, versions, result, decision.)

## Other known risks
| Risk | Mitigation |
|---|---|
| Whisper hallucination on silence/music | VAD, thresholds, flags |
| Mixed simplified/traditional output | optional OpenCC normalization |
| Large model downloads, offline use | model manager, cache dir |
| Disk exhaustion on long videos | preflight, cleanup policy |
| Hard-sub export of a 2h video is slow and fragile | soft_mux, preview render, NVENC, D-013 |
| Browser cannot play source codec | proxy |
| Localhost API abused by other web pages | token + Origin/Host check |
| FFmpeg build license (GPL parts) when packaging | document at Phase 6 |
