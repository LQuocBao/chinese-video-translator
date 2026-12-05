from __future__ import annotations

import gc
import os
import sys
from pathlib import Path
from typing import Any

_API_ROOT = Path(__file__).resolve().parents[3] / "services" / "api"
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.providers.ocr.base import OCRDetection, OCROptions, OCRProvider  # noqa: E402
from app.providers.ocr.sampling import resolve_roi_box  # noqa: E402


def _register_windows_cuda_dlls() -> None:
    if sys.platform != "win32":
        return
    nvidia_root = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if nvidia_root.exists():
        for bin_dir in sorted(nvidia_root.glob("*/bin")):
            if bin_dir.is_dir():
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def _poly_to_bbox(poly: list[list[float]], offset_x: int, offset_y: int) -> dict[str, float]:
    xs = [float(p[0]) + offset_x for p in poly]
    ys = [float(p[1]) + offset_y for p in poly]
    if not xs or not ys:
        return {"x": float(offset_x), "y": float(offset_y), "w": 0.0, "h": 0.0}
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    return {
        "x": round(min_x, 2),
        "y": round(min_y, 2),
        "w": round(max(0.0, max_x - min_x), 2),
        "h": round(max(0.0, max_y - min_y), 2),
    }


class PaddleOCRProvider(OCRProvider):
    """PaddleOCR 3.x GPU/CPU provider running inside the isolated OCR worker venv."""

    def __init__(self, *, device_pref: str = "auto") -> None:
        self._device_pref = device_pref
        self._engine: Any = None
        self._active_lang: str | None = None

    def _get_engine(self, language: str) -> Any:
        if self._engine is not None and self._active_lang == language:
            return self._engine
        _register_windows_cuda_dlls()
        import paddle
        import paddleocr

        use_gpu = (
            self._device_pref != "cpu"
            and paddle.device.is_compiled_with_cuda()
            and paddle.device.cuda.device_count() > 0
        )
        device = "gpu:0" if use_gpu else "cpu"
        self._engine = paddleocr.PaddleOCR(lang=language, device=device)
        self._active_lang = language
        return self._engine

    def release(self) -> None:
        self._engine = None
        self._active_lang = None
        gc.collect()

    def detect(self, frame_path: Path, options: OCROptions) -> list[OCRDetection]:
        import cv2
        import numpy as np

        # Always decode via bytes for Unicode/spaced Windows paths (Rule: ffmpeg-and-media).
        raw_bytes = frame_path.read_bytes()
        img = cv2.imdecode(np.frombuffer(raw_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return []

        height, width = img.shape[:2]
        roi = resolve_roi_box(options.roi_mode, options.custom_roi)
        x0 = int(round(roi.x * width))
        y0 = int(round(roi.y * height))
        x1 = min(width, max(x0 + 1, int(round((roi.x + roi.w) * width))))
        y1 = min(height, max(y0 + 1, int(round((roi.y + roi.h) * height))))
        crop = img[y0:y1, x0:x1]

        engine = self._get_engine(options.language)
        raw_results = engine.predict(crop)
        detections: list[OCRDetection] = []
        for item in raw_results or []:
            rec_texts = item.get("rec_texts") if hasattr(item, "get") else None
            rec_scores = item.get("rec_scores") if hasattr(item, "get") else None
            dt_polys = item.get("dt_polys") if hasattr(item, "get") else None
            if not rec_texts:
                continue
            for idx, txt in enumerate(rec_texts):
                text_str = str(txt).strip()
                if not text_str:
                    continue
                conf = float(rec_scores[idx]) if rec_scores and idx < len(rec_scores) else 0.0
                if conf < options.min_confidence:
                    continue
                poly_raw = dt_polys[idx] if dt_polys is not None and idx < len(dt_polys) else []
                poly_list = [[float(pt[0]) + x0, float(pt[1]) + y0] for pt in poly_raw]
                bbox = _poly_to_bbox(
                    [[float(pt[0]), float(pt[1])] for pt in poly_raw],
                    offset_x=x0,
                    offset_y=y0,
                )
                detections.append(
                    OCRDetection(
                        text=text_str,
                        confidence=round(conf, 4),
                        polygon=poly_list,
                        bbox=bbox,
                        language_script=options.language,
                    )
                )
        return detections
