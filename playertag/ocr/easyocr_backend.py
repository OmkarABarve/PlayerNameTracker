"""EasyOCR jersey-number backend."""

from __future__ import annotations

from typing import Tuple

import cv2
import numpy as np

from playertag.ocr.base import JerseyOcr, digits_only


class EasyOcrJersey(JerseyOcr):
    def __init__(self, gpu: bool = True, upscale: float = 2.5):
        import easyocr

        self.reader = easyocr.Reader(["en"], gpu=gpu, verbose=False)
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
        # EasyOCR expects RGB.
        rgb = cv2.cvtColor(big, cv2.COLOR_BGR2RGB)
        results = self.reader.readtext(
            rgb,
            allowlist="0123456789",
            detail=1,
            paragraph=False,
        )
        # Prefer longer digit strings when confidence is close — stops "23" becoming "3".
        best_text: str | None = None
        best_conf = 0.0
        for _bbox, text, conf in results:
            digits = digits_only(str(text))
            if digits is None:
                continue
            conf_f = float(conf)
            if best_text is None:
                best_text, best_conf = digits, conf_f
                continue
            longer = len(digits) > len(best_text)
            shorter = len(digits) < len(best_text)
            if longer and conf_f + 0.12 >= best_conf:
                best_text, best_conf = digits, conf_f
            elif shorter and conf_f > best_conf + 0.12:
                best_text, best_conf = digits, conf_f
            elif len(digits) == len(best_text) and conf_f > best_conf:
                best_text, best_conf = digits, conf_f
        return best_text, best_conf
