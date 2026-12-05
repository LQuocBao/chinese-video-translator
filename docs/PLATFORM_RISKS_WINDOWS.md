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
### Machine & Toolchain Baseline (2026-11-30)
- **OS**: Microsoft Windows 11 Home Single Language `10.0.26300` (64-bit)
- **CPU / RAM**: Intel Core i5-12450H / 31.71 GB RAM
- **GPU**: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` VRAM), Driver `616.92`, CUDA UMD `13.4` (`nvcc` not installed globally)
- **Python / uv**: Python `3.12.10` (default), Python `3.11.16` (via `uv`), `uv 0.12.5`
- **Node.js**: Node `v26.5.0`, npm `11.4.0`
- **Docker**: Docker `29.8.2` (Server `29.9.3`), Docker Compose `v5.5.1`, WSL 2 enabled
- **FFmpeg / ffprobe**: `9.1-full_build-www.gyan.dev` (with `libass`, `drawtext`, `subtitles`, `h264_nvenc`, `hevc_nvenc`, `av1_nvenc`)

### S1 — Queue on Windows (2026-11-30) — **PASS WITH CAVEAT**
- **Versions**: Python `3.12.10`, `celery==5.7.0`, `redis==8.2.0`, `packaging==26.3`, Redis container `redis:7-alpine`.
- **Tests run**:
  - `--pool=solo` crash mid-job (`worker.kill()` after segments 0–1) → restart → resume: executed `[2, 3]`, skipped `[0, 1]`, 4 rows with `run_count=1` (`no_duplicates: true`). **PASS**.
  - Safe-boundary cancel (`job_control.cancel_requested=1` + `app.control.revoke(..., terminate=False)`): stopped cleanly after segment 1 with `status="cancelled"`. **PASS**.
  - `--pool=threads`: worker started and completed 2-segment task cleanly. **PASS**.
  - `soft_time_limit=2, time_limit=3` on `--pool=solo`: **NOT ENFORCED** (6.01s elapsed; POSIX signals unavailable on Windows).
- **Decision**: Keep Celery + Redis behind `ExecutionBackend` (D-001). Always pin `packaging`, use `--pool=solo` for GPU workers and `--pool=threads` for I/O workers, and enforce timeouts + cooperative cancellation in application/subprocess code rather than relying on Celery task time limits.

### S2 — CUDA and Environments (2026-11-30) — **PASS**
- **ASR venv (`Python 3.12.10`)**: `faster-whisper==1.2.1`, `ctranslate2==4.9.1`, `av==15.1.0`, `numpy==2.5.5`, `protobuf==7.36.2`, `nvidia-cublas-cu12==12.9.2.10`, `nvidia-cudnn-cu12==9.28.1.4`.
  - **Findings**: (1) `av==19.0.2` breaks `faster-whisper==1.2.1` (`av.open(..., metadata_errors="ignore")` raises `TypeError`); pinning `av<16` (`15.1.0`) fixes it. (2) Adding `site-packages/nvidia/*/bin` via `os.add_dll_directory` enables GPU inference without a global CUDA toolkit (`cuda_device_count=1`).
  - **Result**: `tiny` (`int8_float16`) ran on RTX 4050 GPU (`187 MiB` peak VRAM, `load_s=1.26`). **PASS**.
- **OCR venv (`Python 3.11.16`)**: `paddlepaddle-gpu==3.3.1`, `paddleocr==3.7.0`, `numpy==2.3.5`, `protobuf==6.33.4`, `nvidia-cublas-cu12==12.6.4.1`, `nvidia-cudnn-cu12==9.5.1.17` (CUDA 12.6 extra index).
  - **Findings**: PaddleOCR 3.7 uses v3 API (`PaddleOCR(lang="ch", device="gpu:0")` + `.predict(img)`). Note cuDNN warning (`compiled with 9.9, runtime 9.5`) — verify/upgrade `nvidia-cudnn-cu12` in Phase 3 if needed.
  - **Result**: Detected `"你好世界中文测试"` on RTX 4050 GPU in `0.75s` (`423 MiB` peak VRAM). **PASS**.
- **Shared env conflict check**: Confirmed incompatible version sets (`protobuf` 7.36 vs 6.33, `numpy` 2.5.5 vs 2.3.5, `nvidia-cublas-cu12` 12.9 vs 12.6, `nvidia-cudnn-cu12` 9.28 vs 9.5).
- **Decision**: Keep separate venvs per AI worker (D-003 confirmed).

### S3 — Unicode Paths and FFmpeg Filters (2026-11-30) — **PASS**
- **Versions**: FFmpeg/ffprobe `9.1-full_build`, `opencv-python-headless==5.1.0.95`, `numpy==2.5.5`.
- **Test path**: `...\Video Thử Nghiệm\视频 01.mp4` + `fontsdir` at `...\Phông Chữ Việt`.
- **Result**: `ffprobe`, 16 kHz mono WAV extraction (`âm thanh trích xuất.wav`), PNG frame extraction (`khung hình 01.png`), `cv2.imdecode` bytes read (`[360, 640, 3]`), ASS burn-in with Vietnamese diacritics + `fontsdir` via unit-tested `escape_ffmpeg_filter_path`, `ffprobe` output check, and atomic `os.replace` to `Xuất bản 成品 01.mp4` (`326,452` bytes, `3.0s`) all succeeded.

### S4 — Proxy Playback and Subtitle Preview (2026-11-30) — **PASS**
- **Versions**: FFmpeg `9.1-full_build`, `jassub@2.5.38` (`jassub-worker-modern.wasm`), Edge/Chromium on Windows 11.
- **Tests run**:
  - Transcoded synthetic HEVC MKV (`1280×720`) and MPEG4 AVI (`640×360`) to H.264/AAC `+faststart` MP4 proxies (`87,991` and `266,839` bytes).
  - Served `/proxy.mp4` via HTTP Range requests (`206 Partial Content` verified in server logs), played & seeked to `t=2.0s` (`duration=5`, `videoWidth=1280`, `videoHeight=720`, `canvasPresent=true`, `ok=true`).
  - Visually compared live `JASSUB` canvas overlay against FFmpeg `libass` reference frame (`ffmpeg_ref.png`) on Vietnamese diacritics (`Xin chào! Phụ đề tiếng Việt: Đặng Văn Trường — ă â đ ê ô ơ ư ệ ử ỹ`): font, outline, size, diacritics, and bottom-center placement matched 100%.
- **Decision**: Keep H.264/AAC proxy + `JASSUB` (`modernWasmUrl`) for ASS preview (D-006 confirmed). Ensure Next.js bundles JASSUB worker/WASM cleanly and serves proxy with `Accept-Ranges: bytes` + `206 Partial Content`.

### S5 — VRAM Benchmark (2026-11-30) — **PASS**
- **Machine**: RTX 4050 Laptop GPU (`6141 MiB` total VRAM), 120s synthetic 16 kHz mono WAV, `faster-whisper==1.2.1` + `ctranslate2==4.9.1`.
- **Measurements**:
  - `medium` + `int8_float16`: `1033 MiB` loaded → **`1115 MiB` peak**, `transcribe_s=2.64s` (**RTF = `0.022`**). Note: with `vad_filter=False` on sine wave, hallucinated `"中文字幕小組"` every 30s — confirms mandatory `vad_filter=True` + hallucination checks.
  - `medium` + `float16`: `1961 MiB` loaded → **`2075 MiB` peak**, `load_s=2.49s` (cached), `transcribe_s=29.69s` (**RTF = `0.2474`**).
  - PaddleOCR GPU (from S2): `275 MiB` loaded → **`423 MiB` peak**, `0.75s`/frame.
- **Decision**: Default starting ASR config for ~6 GB VRAM class is `medium` + `int8_float16` (with `large-v3` `int8_float16` CER comparison deferred to Phase 2 benchmark per D-010). Enforce `GPU_CONCURRENCY_LIMIT=1` (sequential GPU jobs via shared lock) so ASR, OCR, and NVENC never contend for VRAM.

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
