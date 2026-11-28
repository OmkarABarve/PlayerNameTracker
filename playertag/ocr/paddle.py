"""PaddleOCR jersey-number backend (optional swap)."""

from __future__ import annotations

from typing import Tuple

import cv2
import numpy as np

from playertag.ocr.base import JerseyOcr, digits_only


class PaddleOcrJersey(JerseyOcr):
    def __init__(self, gpu: bool = True, upscale: float = 2.5):
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise ImportError(
                "PaddleOCR is not installed. pip install paddleocr paddlepaddle"
            ) from exc
        self.ocr = PaddleOCR(use_angle_cls=False, lang="en", use_gpu=gpu, show_log=False)
        self.upscale = upscale

    def read_number(self, crop: np.ndarray) -> Tuple[str | None, float]:
        if crop is None or crop.size == 0:
            return None, 0.0
        h, w = crop.shape[:2]
        scale = self.upscale
        if min(h, w) < 40:
            scale = max(scale, 4.0)
        big = cv2.resize(
            crop,
            (max(1, int(w * scale)), max(1, int(h * scale))),
            interpolation=cv2.INTER_CUBIC,
        )
        result = self.ocr.ocr(big, cls=False)
        best_text: str | None = None
        best_conf = 0.0
        if not result:
            return None, 0.0
        for block in result:
            if not block:
                continue
            for line in block:
                text = str(line[1][0])
                conf = float(line[1][1])
                digits = digits_only(text)
                if digits is None:
                    continue
                if conf > best_conf:
                    best_conf = conf
                    best_text = digits
        return best_text, best_conf


def build_ocr(backend: str, gpu: bool = True, upscale: float = 2.5) -> JerseyOcr:
    backend = (backend or "easyocr").lower()
    if backend == "paddle":
        return PaddleOcrJersey(gpu=gpu, upscale=upscale)
    from playertag.ocr.easyocr_backend import EasyOcrJersey

    return EasyOcrJersey(gpu=gpu, upscale=upscale)
