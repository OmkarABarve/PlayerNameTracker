"""ByteTrack wrapper with reset for scene cuts."""

from __future__ import annotations

import supervision as sv


class PlayerTracker:
    def __init__(
        self,
        track_thresh: float = 0.25,
        track_buffer: int = 30,
        match_thresh: float = 0.8,
        frame_rate: int = 25,
    ):
        self.track_thresh = track_thresh
        self.track_buffer = track_buffer
        self.match_thresh = match_thresh
        self.frame_rate = frame_rate
        if not hasattr(sv, "ByteTrack"):
            raise ImportError(
                "supervision.ByteTrack is missing. Pin supervision==0.25.0 "
                "(newer releases removed the built-in ByteTrack tracker)."
            )
        self._tracker = self._make()

    def _make(self) -> sv.ByteTrack:
        # Prefer modern kwargs; fall back for slightly older 0.2x builds.
        try:
            return sv.ByteTrack(
                track_activation_threshold=self.track_thresh,
                lost_track_buffer=self.track_buffer,
                minimum_matching_threshold=self.match_thresh,
                frame_rate=self.frame_rate,
            )
        except TypeError:
            try:
                return sv.ByteTrack(
                    track_thresh=self.track_thresh,
                    track_buffer=self.track_buffer,
                    match_thresh=self.match_thresh,
                    frame_rate=self.frame_rate,
                )
            except TypeError:
                return sv.ByteTrack()

    def update(self, detections: sv.Detections) -> sv.Detections:
        return self._tracker.update_with_detections(detections)

    def reset(self) -> None:
        self._tracker = self._make()
