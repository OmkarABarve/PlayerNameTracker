"""Ultralytics YOLO person (+ optional sports-ball) detector."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import numpy as np
import supervision as sv
from ultralytics import YOLO

COCO_PERSON = 0
COCO_SPORTS_BALL = 32


@dataclass
class DetectBundle:
    persons: sv.Detections
    ball: Optional[tuple[float, float, float, float]]  # xyxy of best ball, or None


class YoloPersonDetector:
    def __init__(
        self,
        model_name: str = "yolo11n.pt",
        imgsz: int = 640,
        conf: float = 0.35,
        device: Optional[str] = None,
        detect_ball: bool = True,
        ball_conf: float = 0.15,
    ):
        self.model = YOLO(model_name)
        self.imgsz = imgsz
        self.conf = conf
        self.device = device
        self.detect_ball = detect_ball
        self.ball_conf = ball_conf

    def detect(self, frame_bgr: np.ndarray) -> sv.Detections:
        """Person-only detections (back-compat)."""
        return self.detect_bundle(frame_bgr).persons

    def detect_bundle(self, frame_bgr: np.ndarray) -> DetectBundle:
        classes: list[int] = [COCO_PERSON]
        if self.detect_ball:
            classes.append(COCO_SPORTS_BALL)
        # Use the lower of the two confidences so soft ball hits are kept,
        # then filter persons / ball separately.
        run_conf = min(self.conf, self.ball_conf) if self.detect_ball else self.conf
        kwargs: dict[str, Any] = {
            "source": frame_bgr,
            "imgsz": self.imgsz,
            "conf": run_conf,
            "classes": classes,
            "verbose": False,
        }
        if self.device is not None:
            kwargs["device"] = self.device
        result = self.model.predict(**kwargs)[0]
        dets = sv.Detections.from_ultralytics(result)
        return self._split(dets)

    def _split(self, dets: sv.Detections) -> DetectBundle:
        if len(dets) == 0 or dets.class_id is None:
            return DetectBundle(persons=dets, ball=None)

        person_mask = dets.class_id == COCO_PERSON
        if dets.confidence is not None:
            person_mask = person_mask & (dets.confidence >= self.conf)
        persons = dets[person_mask]

        ball_xyxy = None
        if self.detect_ball:
            ball_mask = dets.class_id == COCO_SPORTS_BALL
            if dets.confidence is not None:
                ball_mask = ball_mask & (dets.confidence >= self.ball_conf)
            balls = dets[ball_mask]
            if len(balls) > 0:
                # Prefer highest-confidence ball detection.
                if balls.confidence is not None:
                    idx = int(np.argmax(balls.confidence))
                else:
                    idx = 0
                box = balls.xyxy[idx]
                ball_xyxy = (float(box[0]), float(box[1]), float(box[2]), float(box[3]))

        return DetectBundle(persons=persons, ball=ball_xyxy)
