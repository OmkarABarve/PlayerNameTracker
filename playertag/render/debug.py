"""Debug overlays drawn onto the video frame."""

from __future__ import annotations

from typing import List

import cv2
import numpy as np

from playertag.types import DebugTrack


def draw_debug(
    frame_bgr: np.ndarray,
    tracks: List[DebugTrack],
    fps: float,
) -> np.ndarray:
    out = frame_bgr.copy()
    for tr in tracks:
        x1, y1, x2, y2 = [int(v) for v in tr.xyxy]
        color = (40, 220, 40) if tr.locked else (40, 180, 255)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        label = f"#{tr.track_id} {tr.team}"
        if tr.number is not None:
            label += f" n{tr.number}"
        if tr.name:
            label += f" {tr.name}"
        label += f" {tr.ocr_conf:.2f}"
        cv2.putText(
            out,
            label,
            (x1, max(15, y1 - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            color,
            1,
            cv2.LINE_AA,
        )
    cv2.putText(
        out,
        f"{fps:.1f} FPS",
        (12, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    return out
