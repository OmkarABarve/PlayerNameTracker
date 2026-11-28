"""Screen capture stub for a later mss-based source."""

from __future__ import annotations

from typing import Tuple

import numpy as np

from playertag.capture.base import FrameSource


class ScreenSource(FrameSource):
    def read(self) -> Tuple[bool, np.ndarray | None]:
        raise NotImplementedError("Screen capture (mss) is not part of this build")

    @property
    def frame_size(self) -> Tuple[int, int]:
        raise NotImplementedError("Screen capture (mss) is not part of this build")
