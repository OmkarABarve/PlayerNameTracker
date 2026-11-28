"""Keep a stable ball position across brief YOLO misses."""

from __future__ import annotations

from typing import Optional, Sequence, Tuple


class BallHold:
    """
    Broadcast ball detections flicker. Hold the last good box for a few
    frames and lightly smooth the centre so near-ball labels do not blink.
    """

    def __init__(
        self,
        hold_frames: int = 25,
        ema_alpha: float = 0.45,
        max_box_area_frac: float = 0.02,
    ):
        self.hold_frames = max(0, int(hold_frames))
        self.ema_alpha = float(ema_alpha)
        self.max_box_area_frac = float(max_box_area_frac)
        self._ball: Optional[Tuple[float, float, float, float]] = None
        self._missed = 0
        self._frame_w = 1280
        self._frame_h = 720

    def reset(self) -> None:
        self._ball = None
        self._missed = 0

    def _plausible(self, xyxy: Sequence[float], frame_w: int, frame_h: int) -> bool:
        x1, y1, x2, y2 = [float(v) for v in xyxy]
        w = max(0.0, x2 - x1)
        h = max(0.0, y2 - y1)
        if w < 2 or h < 2:
            return False
        area = w * h
        frame_area = max(1, frame_w * frame_h)
        if area > self.max_box_area_frac * frame_area:
            return False
        # Ball is usually roughly round-ish; reject long thin false positives.
        aspect = w / max(h, 1e-6)
        if aspect > 3.0 or aspect < 1.0 / 3.0:
            return False
        return True

    def update(
        self,
        detection: Optional[Sequence[float]],
        frame_w: int,
        frame_h: int,
    ) -> Optional[Tuple[float, float, float, float]]:
        self._frame_w = frame_w
        self._frame_h = frame_h

        if detection is not None and self._plausible(detection, frame_w, frame_h):
            x1, y1, x2, y2 = [float(v) for v in detection]
            if self._ball is None or self.ema_alpha >= 1.0:
                self._ball = (x1, y1, x2, y2)
            else:
                a = self.ema_alpha
                px1, py1, px2, py2 = self._ball
                self._ball = (
                    a * x1 + (1 - a) * px1,
                    a * y1 + (1 - a) * py1,
                    a * x2 + (1 - a) * px2,
                    a * y2 + (1 - a) * py2,
                )
            self._missed = 0
            return self._ball

        if self._ball is None:
            return None
        self._missed += 1
        if self._missed > self.hold_frames:
            self._ball = None
            return None
        return self._ball

    @property
    def visible(self) -> bool:
        return self._ball is not None and self._missed == 0

    @property
    def held(self) -> bool:
        return self._ball is not None and self._missed > 0
