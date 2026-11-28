---
trigger: model_decision
description: "Apply when writing code that runs FFmpeg or ffprobe, extracts audio or frames, renders subtitles, cuts clips, or exports video."
---

# FFmpeg and media rules
- Build commands as argument arrays. Never interpolate user text or paths into shell strings.
- Use the single shared helper to escape paths and font directories inside FFmpeg filter strings (Windows colons and backslashes). Test with paths like `D:\Video Thử Nghiệm\视频 01.mp4`.
- Read images through bytes decoding (`cv2.imdecode`) for non-ASCII paths.
- Use frame PTS, not frame index, for times. Convert chunk-relative times to episode-absolute milliseconds before persisting.
- Output aspect ratio and orientation always equal the source (never crop, pad or reframe). Use display dimensions after rotation and SAR for ASS `PlayResX/PlayResY`.
- Render to a temp file, verify with ffprobe, then atomically rename. Never overwrite source media. Keep render logs.
- Never load a whole video or audio file into memory.
- Use the skill `verify-export-output` before claiming an export works.
