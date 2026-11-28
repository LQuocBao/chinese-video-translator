# Phase 2 — Media and ASR
- [ ] Import (restricted roots/upload) + ffprobe metadata; audio stream selection.
- [ ] Proxy/waveform/thumbnail job; disk preflight.
- [ ] Audio extraction 16 kHz mono; segmentation + checkpoint model.
- [ ] faster-whisper provider in its own venv; VAD, thresholds, flags; optional OpenCC.
- [ ] Timestamp normalization to absolute ms; boundary reconciliation; raw output stored.
- [ ] VRAM benchmark; record default model/compute type.
Gate: short clip produces entries; multi-chunk boundary test passes; kill/restart resumes without duplicates; Unicode path test passes.
- [ ] (v4) Jobs, segments and checkpoints are per episode; series fan-out creates one job per episode with aggregate status. Episode timelines start at 0 ms.
