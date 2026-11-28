"""Pick the N players closest to the ball."""

from __future__ import annotations

from typing import List, Optional, Sequence, Set, Tuple

import numpy as np


def player_anchor(xyxy: Sequence[float]) -> Tuple[float, float]:
    """Use feet (bottom-centre) — closest point to a ground ball."""
    x1, y1, x2, y2 = [float(v) for v in xyxy]
    return 0.5 * (x1 + x2), y2


def ball_center(xyxy: Sequence[float]) -> Tuple[float, float]:
    x1, y1, x2, y2 = [float(v) for v in xyxy]
    return 0.5 * (x1 + x2), 0.5 * (y1 + y2)


def nearest_track_ids(
    track_ids: Sequence[int],
    boxes: np.ndarray,
    ball_xyxy: Optional[Sequence[float]],
    count: int,
) -> Set[int]:
    """
    Return up to `count` track IDs nearest the ball.

    If the ball is missing, return an empty set (no names shown).
    """
    if ball_xyxy is None or count <= 0 or len(track_ids) == 0:
        return set()
    bx, by = ball_center(ball_xyxy)
    scored: List[Tuple[float, int]] = []
    for i, tid in enumerate(track_ids):
        ax, ay = player_anchor(boxes[i])
        dist = (ax - bx) ** 2 + (ay - by) ** 2
        scored.append((dist, int(tid)))
    scored.sort(key=lambda item: item[0])
    return {tid for _, tid in scored[: int(count)]}


class FocusHold:
    """
    Keep the near-ball player set stable when distances jitter between frames.
    A player stays focused for sticky_frames after leaving the top-N.
    """

    def __init__(self, sticky_frames: int = 12):
        self.sticky_frames = max(0, int(sticky_frames))
        self._ages: dict[int, int] = {}

    def reset(self) -> None:
        self._ages.clear()

    def update(self, selected: Set[int], live_ids: Set[int]) -> Set[int]:
        # Refresh ages for currently selected tracks.
        for tid in selected:
            self._ages[tid] = 0

        # Age everyone else; drop dead tracks.
        for tid in list(self._ages):
            if tid not in live_ids:
                del self._ages[tid]
                continue
            if tid not in selected:
                self._ages[tid] += 1
                if self._ages[tid] > self.sticky_frames:
                    del self._ages[tid]

        return set(self._ages.keys())
