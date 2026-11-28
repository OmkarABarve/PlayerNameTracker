"""EMA smoothing for label anchors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple


@dataclass
class LabelAnchor:
    x: float
    y: float
    name: str
    track_id: int


class EmaSmoother:
    def __init__(self, alpha: float = 0.35, position: str = "above"):
        self.alpha = alpha
        self.position = "below" if str(position).lower() == "below" else "above"
        self._state: Dict[int, Tuple[float, float]] = {}

    def set_position(self, position: str) -> None:
        self.position = "below" if str(position).lower() == "below" else "above"

    def reset(self) -> None:
        self._state.clear()

    def prune(self, live_ids: set[int]) -> None:
        for tid in list(self._state):
            if tid not in live_ids:
                del self._state[tid]

    def update(
        self,
        track_id: int,
        xyxy: Sequence[float],
        name: str,
    ) -> LabelAnchor:
        x1, y1, x2, y2 = [float(v) for v in xyxy]
        cx = 0.5 * (x1 + x2)
        if self.position == "below":
            cy = y2 + 8.0
        else:
            cy = y1 - 8.0
        if track_id in self._state:
            px, py = self._state[track_id]
            sx = self.alpha * cx + (1.0 - self.alpha) * px
            sy = self.alpha * cy + (1.0 - self.alpha) * py
        else:
            sx, sy = cx, cy
        self._state[track_id] = (sx, sy)
        return LabelAnchor(x=sx, y=sy, name=name, track_id=track_id)
