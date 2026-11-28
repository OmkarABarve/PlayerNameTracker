"""Scene-cut detection via downscaled grayscale frame difference."""

from __future__ import annotations

from typing import Optional

import cv2
import numpy as np


class SceneCutDetector:
    def __init__(self, threshold: float = 0.45, downscale: int = 64):
        self.threshold = threshold
        self.downscale = downscale
        self._prev: Optional[np.ndarray] = None

    def reset(self) -> None:
        self._prev = None

    def update(self, frame_bgr: np.ndarray) -> bool:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (self.downscale, self.downscale), interpolation=cv2.INTER_AREA)
        small_f = small.astype(np.float32) / 255.0
        if self._prev is None:
            self._prev = small_f
            return False
        diff = float(np.mean(np.abs(small_f - self._prev)))
        self._prev = small_f
        return diff >= self.threshold
