from __future__ import annotations

import gc
import sys
from pathlib import Path
from typing import Any

_API_ROOT = Path(__file__).resolve().parents[3] / "services" / "api"
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.providers.asr.base import ASROptions, ASRProvider, ASRResult, ASRSegment  # noqa: E402

from asr_worker.gpu_lock import register_windows_cuda_dlls  # noqa: E402


def _apply_opencc(text: str, mode: str | None) -> str:
    if not mode:
        return text
    from opencc import OpenCC  # type: ignore[import-untyped]

    converter = OpenCC(mode)
    return str(converter.convert(text))


class FasterWhisperProvider(ASRProvider):
    """faster-whisper provider running inside the isolated ASR worker venv."""

    def __init__(self, *, device_pref: str = "auto", download_root: Path | None = None) -> None:
        self._device_pref = device_pref
        self._download_root = download_root

    def _resolve_device_and_compute(self, requested_compute: str) -> tuple[str, str]:
        register_windows_cuda_dlls()
        import ctranslate2

        cuda_count = ctranslate2.get_cuda_device_count()
        if self._device_pref == "cpu" or cuda_count < 1:
            cpu_compute = "int8" if "int8" in requested_compute else "float32"
            return "cpu", cpu_compute
        return "cuda", requested_compute

    def transcribe(self, audio_path: Path, options: ASROptions) -> ASRResult:
        device, compute_type = self._resolve_device_and_compute(options.compute_type)
        import faster_whisper

        kwargs: dict[str, Any] = {
            "device": device,
            "compute_type": compute_type,
        }
        if self._download_root is not None:
            self._download_root.mkdir(parents=True, exist_ok=True)
            kwargs["download_root"] = str(self._download_root)

        model = faster_whisper.WhisperModel(options.model_name, **kwargs)
        try:
            seg_iter, info = model.transcribe(
                str(audio_path),
                language=options.language,
                vad_filter=options.vad_filter,
                condition_on_previous_text=options.condition_on_previous_text,
                initial_prompt=options.initial_prompt,
            )
            raw_segments: list[dict[str, Any]] = []
            segments: list[ASRSegment] = []
            for seg in seg_iter:
                orig_text = seg.text.strip()
                norm_text = _apply_opencc(orig_text, options.opencc_mode)
                raw_segments.append(
                    {
                        "start": float(seg.start),
                        "end": float(seg.end),
                        "text": orig_text,
                        "normalized_text": norm_text,
                        "avg_logprob": getattr(seg, "avg_logprob", None),
                        "no_speech_prob": getattr(seg, "no_speech_prob", None),
                    }
                )
                segments.append(
                    ASRSegment(
                        start_ms=max(0, int(round(float(seg.start) * 1000))),
                        end_ms=max(1, int(round(float(seg.end) * 1000))),
                        text=norm_text,
                        avg_logprob=getattr(seg, "avg_logprob", None),
                        no_speech_prob=getattr(seg, "no_speech_prob", None),
                        metadata={"raw_text": orig_text, "opencc_mode": options.opencc_mode},
                    )
                )

            return ASRResult(
                provider_name="faster-whisper",
                model_name=options.model_name,
                compute_type=compute_type,
                device=device,
                language=getattr(info, "language", options.language),
                duration_ms=max(0, int(round(float(getattr(info, "duration", 0.0)) * 1000))),
                segments=segments,
                raw_payload={
                    "provider": "faster-whisper",
                    "model_name": options.model_name,
                    "compute_type": compute_type,
                    "device": device,
                    "language": getattr(info, "language", options.language),
                    "language_probability": getattr(info, "language_probability", None),
                    "segments": raw_segments,
                },
            )
        finally:
            del model
            gc.collect()
