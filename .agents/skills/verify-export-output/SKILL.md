---
name: verify-export-output
description: Verifies a rendered MP4 or clip from the Chinese Video Translator export pipeline using ffprobe and sample frames. Use before claiming any export, clip, or subtitle burn-in works.
---

# Verify export output

1. Probe source and output with ffprobe (JSON output of format and streams). Use argument lists in code; in a terminal, quote Windows paths carefully.
2. Check and report in a table:
   - Display width, height and rotation equal the source (orientation and aspect ratio preserved).
   - Audio stream present and codec as expected; no unintended audio drops.
   - Duration within tolerance of the expected value (clip length or full length).
   - Video codec, frame rate, bitrate or CRF match the chosen preset.
3. Extract frames at known subtitle times and inspect them: Vietnamese diacritics render correctly, text is inside the frame and the safe-zone margins, original Chinese text is covered only where regions were configured.
4. For clips, confirm subtitle times were re-based to the clip start and A/V sync holds at the start and end.
5. Confirm the source file is unchanged (hash or size and modified time) and the output was written via temp file and atomic rename.
6. If any check fails, report it as failed. Do not claim success.
