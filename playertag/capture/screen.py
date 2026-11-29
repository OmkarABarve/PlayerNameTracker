"""Screen / window-region capture via mss (VLC, browser, broadcast player)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from playertag.capture.base import FrameSource


@dataclass(frozen=True)
class ScreenRegion:
    left: int
    top: int
    width: int
    height: int
    monitor: int = 1  # mss monitor index; 1 = first real display

    def as_mss_dict(self) -> dict:
        return {
            "left": int(self.left),
            "top": int(self.top),
            "width": max(1, int(self.width)),
            "height": max(1, int(self.height)),
        }

    @property
    def size(self) -> Tuple[int, int]:
        return max(1, int(self.width)), max(1, int(self.height))


def region_from_config(cfg: dict) -> ScreenRegion:
    screen = cfg.get("screen", {}) if isinstance(cfg, dict) else {}
    return ScreenRegion(
        left=int(screen.get("left", 0)),
        top=int(screen.get("top", 0)),
        width=int(screen.get("width", 1280)),
        height=int(screen.get("height", 720)),
        monitor=int(screen.get("monitor", 1)),
    )


class ScreenSource(FrameSource):
    """
    Grab BGR frames from a rectangular screen region.

    Intended for an external player (VLC file playback, browser stream,
    broadcast app). This is separate from VideoFileSource.
    """

    def __init__(self, region: ScreenRegion, target_fps: float = 25.0):
        try:
            import mss
        except ImportError as exc:
            raise ImportError(
                "Screen stream mode needs mss. Install with: pip install mss"
            ) from exc

        self.region = region
        self._target_fps = float(target_fps) if target_fps > 1e-3 else 25.0
        self._mss = mss.mss()
        self._grab = region.as_mss_dict()
        # Validate monitor exists; region is absolute screen coords.
        if region.monitor < 0 or region.monitor >= len(self._mss.monitors):
            raise ValueError(
                f"screen.monitor={region.monitor} is invalid; "
                f"available 0..{len(self._mss.monitors) - 1} (0=virtual all)"
            )
        self._width, self._height = region.size

    def read(self) -> Tuple[bool, np.ndarray | None]:
        import cv2

        shot = self._mss.grab(self._grab)
        # mss returns BGRA.
        frame = np.asarray(shot, dtype=np.uint8)
        if frame.size == 0:
            return False, None
        bgr = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        return True, bgr

    @property
    def frame_size(self) -> Tuple[int, int]:
        return self._width, self._height

    @property
    def fps(self) -> float:
        return self._target_fps

    def set_region(self, region: ScreenRegion) -> None:
        self.region = region
        self._grab = region.as_mss_dict()
        self._width, self._height = region.size

    def release(self) -> None:
        try:
            self._mss.close()
        except Exception:
            pass
