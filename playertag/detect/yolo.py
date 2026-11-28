"""Ultralytics YOLO person detector."""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import supervision as sv
from ultralytics import YOLO


class YoloPersonDetector:
    def __init__(
        self,
        model_name: str = "yolo11n.pt",
        imgsz: int = 640,
        conf: float = 0.35,
        device: Optional[str] = None,
    ):
        self.model = YOLO(model_name)
        self.imgsz = imgsz
        self.conf = conf
        self.device = device

    def detect(self, frame_bgr: np.ndarray) -> sv.Detections:
        kwargs: dict[str, Any] = {
            "source": frame_bgr,
            "imgsz": self.imgsz,
            "conf": self.conf,
            "classes": [0],  # COCO person
            "verbose": False,
        }
        if self.device is not None:
            kwargs["device"] = self.device
        result = self.model.predict(**kwargs)[0]
        return sv.Detections.from_ultralytics(result)
