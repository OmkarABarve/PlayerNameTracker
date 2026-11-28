"""Shared result types for the pipeline / UI boundary."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np

from playertag.smooth.ema import LabelAnchor


@dataclass
class DebugTrack:
    track_id: int
    xyxy: tuple[float, float, float, float]
    team: str
    number: Optional[int]
    name: Optional[str]
    ocr_conf: float
    locked: bool


@dataclass
class FrameResult:
    frame_bgr: np.ndarray
    labels: List[LabelAnchor] = field(default_factory=list)
    debug_tracks: List[DebugTrack] = field(default_factory=list)
    fps: float = 0.0
    frame_index: int = 0
    scene_cut: bool = False
    ball_xyxy: Optional[tuple[float, float, float, float]] = None
    focus_mode: str = "all"
