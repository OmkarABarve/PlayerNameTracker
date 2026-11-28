"""Frame source interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Tuple

import numpy as np


class FrameSource(ABC):
    """Abstract video / capture source returning BGR frames."""

    @abstractmethod
    def read(self) -> Tuple[bool, np.ndarray | None]:
        """Return (ok, bgr_frame). ok is False at end-of-stream or failure."""

    @property
    @abstractmethod
    def frame_size(self) -> Tuple[int, int]:
        """(width, height) of source frames."""

    @property
    def fps(self) -> float:
        return 25.0

    def seek(self, frame_index: int) -> bool:
        return False

    def release(self) -> None:
        return None

    def __enter__(self) -> "FrameSource":
        return self

    def __exit__(self, *args: object) -> None:
        self.release()
