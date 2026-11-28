"""Reject tiny boxes and detections whose feet are not on grass."""

from __future__ import annotations

import numpy as np
import supervision as sv


def filter_player_detections(
    frame_bgr: np.ndarray,
    detections: sv.Detections,
    *,
    min_box_area: int = 800,
    grass_hue_low: int = 35,
    grass_hue_high: int = 95,
    grass_sat_min: int = 40,
    grass_ratio_min: float = 0.25,
) -> sv.Detections:
    if len(detections) == 0:
        return detections

    import cv2

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    h, w = frame_bgr.shape[:2]
    keep: list[int] = []

    for i, xyxy in enumerate(detections.xyxy):
        x1, y1, x2, y2 = [int(v) for v in xyxy]
        area = max(0, x2 - x1) * max(0, y2 - y1)
        if area < min_box_area:
            continue

        # Sample a strip under the feet (or at the bottom of the box).
        foot_y1 = min(h - 1, max(0, y2 - max(4, int(0.08 * (y2 - y1)))))
        foot_y2 = min(h, y2 + max(4, int(0.04 * (y2 - y1))))
        foot_x1 = max(0, x1)
        foot_x2 = min(w, x2)
        patch = hsv[foot_y1:foot_y2, foot_x1:foot_x2]
        if patch.size == 0:
            continue
        hue = patch[:, :, 0]
        sat = patch[:, :, 1]
        grass = (
            (hue >= grass_hue_low)
            & (hue <= grass_hue_high)
            & (sat >= grass_sat_min)
        )
        ratio = float(np.mean(grass))
        # Close-ups may fail the grass gate; keep large boxes anyway.
        if ratio >= grass_ratio_min or area >= 0.08 * h * w:
            keep.append(i)

    if not keep:
        return detections[np.array([], dtype=bool)]
    mask = np.zeros(len(detections), dtype=bool)
    mask[np.array(keep, dtype=int)] = True
    return detections[mask]
