"""Map frame coordinates into a letterboxed video widget."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class LetterboxMapping:
    scale: float
    offset_x: float
    offset_y: float
    frame_w: int
    frame_h: int
    widget_w: int
    widget_h: int

    def frame_to_widget(self, x: float, y: float) -> Tuple[float, float]:
        return self.offset_x + x * self.scale, self.offset_y + y * self.scale

    def widget_to_frame(self, x: float, y: float) -> Tuple[float, float]:
        if self.scale <= 0:
            return 0.0, 0.0
        return (x - self.offset_x) / self.scale, (y - self.offset_y) / self.scale


def letterbox_mapping(
    frame_w: int,
    frame_h: int,
    widget_w: int,
    widget_h: int,
) -> LetterboxMapping:
    if frame_w <= 0 or frame_h <= 0 or widget_w <= 0 or widget_h <= 0:
        return LetterboxMapping(1.0, 0.0, 0.0, frame_w, frame_h, widget_w, widget_h)
    scale = min(widget_w / frame_w, widget_h / frame_h)
    content_w = frame_w * scale
    content_h = frame_h * scale
    offset_x = 0.5 * (widget_w - content_w)
    offset_y = 0.5 * (widget_h - content_h)
    return LetterboxMapping(
        scale=scale,
        offset_x=offset_x,
        offset_y=offset_y,
        frame_w=frame_w,
        frame_h=frame_h,
        widget_w=widget_w,
        widget_h=widget_h,
    )
