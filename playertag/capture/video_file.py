"""OpenCV video-file frame source."""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import cv2
import numpy as np

from playertag.capture.base import FrameSource


class VideoFileSource(FrameSource):
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"Video not found: {self.path}")
        self._cap = cv2.VideoCapture(str(self.path))
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open video: {self.path}")
        self._width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self._height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(self._cap.get(cv2.CAP_PROP_FPS) or 0.0)
        self._fps = fps if fps > 1e-3 else 25.0
        self._frame_count = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        self._index = -1

    def read(self) -> Tuple[bool, np.ndarray | None]:
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return False, None
        self._index += 1
        return True, frame

    @property
    def frame_size(self) -> Tuple[int, int]:
        return self._width, self._height

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def frame_count(self) -> int:
        return self._frame_count

    @property
    def index(self) -> int:
        return self._index

    def seek(self, frame_index: int) -> bool:
        ok = bool(self._cap.set(cv2.CAP_PROP_POS_FRAMES, float(frame_index)))
        if ok:
            self._index = frame_index - 1
        return ok

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None  # type: ignore[assignment]
