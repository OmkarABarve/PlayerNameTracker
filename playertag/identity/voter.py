"""Per-track high-confidence identity lock."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, Optional, Set

from playertag.roster.base import RosterProvider


@dataclass
class TrackIdentity:
    track_id: int
    team: Optional[str] = None
    number: Optional[int] = None
    name: Optional[str] = None
    locked: bool = False
    last_ocr_conf: float = 0.0
    team_mismatch_streak: int = 0
    high_reads: Deque[tuple[int, float]] = field(default_factory=lambda: deque(maxlen=12))
    candidate_reads: Deque[tuple[int, float]] = field(default_factory=lambda: deque(maxlen=16))


class IdentityLock:
    def __init__(
        self,
        roster: RosterProvider,
        *,
        lock_confidence: float = 0.92,
        lock_min_reads: int = 1,
        soft_lock_confidence: float = 0.75,
        soft_lock_min_reads: int = 3,
        relock_confidence: float = 0.85,
        relock_min_reads: int = 4,
        min_confidence: float = 0.45,
        team_mismatch_frames: int = 12,
    ):
        self.roster = roster
        self.lock_confidence = lock_confidence
        self.lock_min_reads = lock_min_reads
        self.soft_lock_confidence = soft_lock_confidence
        self.soft_lock_min_reads = soft_lock_min_reads
        self.relock_confidence = relock_confidence
        self.relock_min_reads = relock_min_reads
        self.min_confidence = min_confidence
        self.team_mismatch_frames = team_mismatch_frames
        self._tracks: Dict[int, TrackIdentity] = {}

    def reset(self) -> None:
        self._tracks.clear()

    def get(self, track_id: int) -> TrackIdentity:
        if track_id not in self._tracks:
            self._tracks[track_id] = TrackIdentity(track_id=track_id)
        return self._tracks[track_id]

    def prune(self, live_ids: Set[int]) -> None:
        dead = [tid for tid in self._tracks if tid not in live_ids]
        for tid in dead:
            del self._tracks[tid]

    def update_team(self, track_id: int, team: str) -> None:
        tr = self.get(track_id)
        if tr.locked and tr.team and team not in (tr.team, "unknown"):
            tr.team_mismatch_streak += 1
            if tr.team_mismatch_streak >= self.team_mismatch_frames:
                self._clear_lock(tr)
        else:
            if team != "unknown":
                tr.team_mismatch_streak = 0
                tr.team = team
            elif tr.team is None:
                tr.team = team

    def _clear_lock(self, tr: TrackIdentity) -> None:
        tr.locked = False
        tr.number = None
        tr.name = None
        tr.high_reads.clear()
        tr.candidate_reads.clear()
        tr.team_mismatch_streak = 0

    def _resolve_name(self, team: Optional[str], number: int) -> Optional[str]:
        if team and team != "unknown":
            return self.roster.lookup(team, number)
        return self.roster.lookup(None, number)

    def observe_ocr(self, track_id: int, number_text: Optional[str], confidence: float) -> None:
        tr = self.get(track_id)
        tr.last_ocr_conf = confidence
        if number_text is None or confidence < self.min_confidence:
            return
        try:
            number = int(number_text)
        except ValueError:
            return

        if tr.locked:
            if number == tr.number:
                return
            if confidence >= self.relock_confidence:
                tr.candidate_reads.append((number, confidence))
                if self._count_number(tr.candidate_reads, number, self.relock_confidence) >= self.relock_min_reads:
                    name = self._resolve_name(tr.team, number)
                    if name:
                        tr.number = number
                        tr.name = name
                        tr.candidate_reads.clear()
                        tr.high_reads.clear()
            return

        # Not locked yet.
        tr.high_reads.append((number, confidence))
        # Hard lock path.
        if (
            confidence >= self.lock_confidence
            and self._count_number(tr.high_reads, number, self.lock_confidence) >= self.lock_min_reads
        ):
            name = self._resolve_name(tr.team, number)
            if name:
                tr.locked = True
                tr.number = number
                tr.name = name
                return
        # Soft lock path: several agreeing slightly softer reads.
        if self._count_number(tr.high_reads, number, self.soft_lock_confidence) >= self.soft_lock_min_reads:
            name = self._resolve_name(tr.team, number)
            if name:
                tr.locked = True
                tr.number = number
                tr.name = name

    @staticmethod
    def _count_number(reads: Deque[tuple[int, float]], number: int, min_conf: float) -> int:
        return sum(1 for n, c in reads if n == number and c >= min_conf)

    def label_for(self, track_id: int) -> Optional[str]:
        tr = self._tracks.get(track_id)
        if tr and tr.locked and tr.name:
            return tr.name
        return None
