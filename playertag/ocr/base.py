"""OCR interface for jersey numbers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Tuple

import numpy as np


class JerseyOcr(ABC):
    """Read a shirt number from a torso crop."""

    @abstractmethod
    def read_number(self, crop: np.ndarray) -> Tuple[str | None, float]:
        """Return (digit_text_or_None, confidence in [0, 1])."""


def digits_only(text: str) -> str | None:
    cleaned = "".join(ch for ch in text if ch.isdigit())
    if not cleaned:
        return None
    if len(cleaned) > 2:
        cleaned = cleaned[:2]
    return cleaned
