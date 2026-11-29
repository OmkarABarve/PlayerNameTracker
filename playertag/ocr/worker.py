"""Background OCR worker: never blocks the frame loop."""

from __future__ import annotations

import queue
import threading
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import numpy as np

from playertag.ocr.base import JerseyOcr


@dataclass
class OcrJob:
    track_id: int
    crop: np.ndarray
    frame_index: int
    cx: float = 0.0
    cy: float = 0.0


@dataclass
class OcrResult:
    track_id: int
    text: Optional[str]
    confidence: float
    frame_index: int
    cx: float = 0.0
    cy: float = 0.0


class OcrWorker:
    def __init__(self, ocr: JerseyOcr, maxsize: int = 8):
        self.ocr = ocr
        self._jobs: queue.Queue[Optional[OcrJob]] = queue.Queue(maxsize=maxsize)
        self._results: queue.Queue[OcrResult] = queue.Queue()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="ocr-worker", daemon=True)
        self._pending: Dict[int, int] = {}
        self._thread.start()

    def submit(
        self,
        track_id: int,
        crop: np.ndarray,
        frame_index: int,
        *,
        cx: float = 0.0,
        cy: float = 0.0,
    ) -> bool:
        """Non-blocking submit. Returns False if queue is full."""
        job = OcrJob(
            track_id=track_id,
            crop=crop.copy(),
            frame_index=frame_index,
            cx=float(cx),
            cy=float(cy),
        )
        try:
            self._jobs.put_nowait(job)
            self._pending[track_id] = frame_index
            return True
        except queue.Full:
            return False

    def is_pending(self, track_id: int) -> bool:
        return track_id in self._pending

    def poll(self) -> list[OcrResult]:
        out: list[OcrResult] = []
        while True:
            try:
                res = self._results.get_nowait()
            except queue.Empty:
                break
            self._pending.pop(res.track_id, None)
            out.append(res)
        return out

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                job = self._jobs.get(timeout=0.1)
            except queue.Empty:
                continue
            if job is None:
                break
            text, conf = self.ocr.read_number(job.crop)
            self._results.put(
                OcrResult(
                    track_id=job.track_id,
                    text=text,
                    confidence=float(conf),
                    frame_index=job.frame_index,
                    cx=job.cx,
                    cy=job.cy,
                )
            )

    def stop(self) -> None:
        self._stop.set()
        try:
            self._jobs.put_nowait(None)
        except queue.Full:
            pass
        self._thread.join(timeout=2.0)
