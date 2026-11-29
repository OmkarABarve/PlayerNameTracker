"""Per-track high-confidence identity lock."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Set, Tuple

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
    cx: float = 0.0
    cy: float = 0.0
    high_reads: Deque[tuple[int, float]] = field(default_factory=lambda: deque(maxlen=12))
    candidate_reads: Deque[tuple[int, float]] = field(default_factory=lambda: deque(maxlen=16))


@dataclass
class _Handoff:
    """Locked identity kept briefly after a track id dies (ByteTrack flip)."""

    team: Optional[str]
    number: int
    name: str
    cx: float
    cy: float
    frames_left: int


class IdentityLock:
    """
    Default (all mode): sticky names once locked; shared jersey numbers always
    need a known shirt team (stops Lovren←Fernando). Wrong-club colour for a
    few frames clears the lock. Track-id flips reattach via spatial handoff.

    `strict=True` (near_ball): immediate wrong-club clear + extra digit reads.
    """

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
        require_team: bool = False,
        single_digit_min_reads: int = 1,
        shared_number_min_reads: int = 1,
        strict: bool = False,
        handoff_frames: int = 60,
        handoff_max_dist: float = 110.0,
        wrong_club_frames: int = 3,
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
        self.require_team = require_team
        self.single_digit_min_reads = max(1, int(single_digit_min_reads))
        self.shared_number_min_reads = max(1, int(shared_number_min_reads))
        self.strict = bool(strict)
        self.handoff_frames = max(1, int(handoff_frames))
        self.handoff_max_dist = float(handoff_max_dist)
        self.wrong_club_frames = max(1, int(wrong_club_frames))
        self._tracks: Dict[int, TrackIdentity] = {}
        self._handoffs: List[_Handoff] = []

    def reset(self) -> None:
        self._tracks.clear()
        self._handoffs.clear()

    def get(self, track_id: int) -> TrackIdentity:
        if track_id not in self._tracks:
            self._tracks[track_id] = TrackIdentity(track_id=track_id)
        return self._tracks[track_id]

    def set_anchor(self, track_id: int, cx: float, cy: float) -> None:
        tr = self.get(track_id)
        tr.cx = float(cx)
        tr.cy = float(cy)

    def prune(self, live_ids: Set[int]) -> None:
        """Legacy hard prune — prefer prune_with_handoff in the live pipeline."""
        dead = [tid for tid in self._tracks if tid not in live_ids]
        for tid in dead:
            del self._tracks[tid]

    def reattach_handoffs(
        self,
        centers: Dict[int, Tuple[float, float]],
        claimed_names: Optional[Set[str]] = None,
    ) -> None:
        """Pull ghost names onto nearby unlocked live tracks (call before labelling)."""
        claimed = claimed_names if claimed_names is not None else set()
        if not self._handoffs or not centers:
            return
        used_ghosts: Set[int] = set()
        for live_id, (cx, cy) in centers.items():
            tr = self.get(live_id)
            if tr.locked:
                if tr.name:
                    claimed.add(tr.name)
                continue
            best_i = None
            best_d = self.handoff_max_dist
            for i, g in enumerate(self._handoffs):
                if i in used_ghosts or g.name in claimed:
                    continue
                if (
                    tr.team
                    and tr.team != "unknown"
                    and g.team
                    and g.team != "unknown"
                    and tr.team != g.team
                ):
                    continue
                if tr.team and tr.team != "unknown" and not self._name_fits_team(
                    g.name, tr.team, g.number
                ):
                    continue
                d = ((cx - g.cx) ** 2 + (cy - g.cy) ** 2) ** 0.5
                if d < best_d:
                    best_d = d
                    best_i = i
            if best_i is None:
                continue
            g = self._handoffs[best_i]
            tr.locked = True
            tr.number = g.number
            tr.name = g.name
            if g.team and g.team != "unknown":
                tr.team = g.team
            tr.cx, tr.cy = cx, cy
            tr.high_reads.clear()
            tr.candidate_reads.clear()
            claimed.add(g.name)
            used_ghosts.add(best_i)
        if used_ghosts:
            self._handoffs = [g for i, g in enumerate(self._handoffs) if i not in used_ghosts]

    def prune_with_handoff(
        self,
        live_ids: Set[int],
        centers: Dict[int, Tuple[float, float]],
        claimed_names: Optional[Set[str]] = None,
    ) -> None:
        """
        Age ghosts, stash dead locked tracks, then try one more reattach pass.
        """
        claimed = claimed_names if claimed_names is not None else set()

        kept: List[_Handoff] = []
        for g in self._handoffs:
            g.frames_left -= 1
            if g.frames_left > 0 and g.name not in claimed:
                kept.append(g)
        self._handoffs = kept

        dead = [tid for tid in self._tracks if tid not in live_ids]
        for tid in dead:
            tr = self._tracks[tid]
            if tr.locked and tr.name and tr.number is not None:
                if tr.name not in claimed:
                    self._handoffs.append(
                        _Handoff(
                            team=tr.team,
                            number=int(tr.number),
                            name=tr.name,
                            cx=tr.cx,
                            cy=tr.cy,
                            frames_left=self.handoff_frames,
                        )
                    )
            del self._tracks[tid]

        self.reattach_handoffs(centers, claimed_names=claimed)

    def set_team_mismatch_frames(self, frames: int) -> None:
        self.team_mismatch_frames = max(1, int(frames))

    def set_strict(self, strict: bool) -> None:
        self.strict = bool(strict)

    def _name_fits_team(self, name: Optional[str], team: Optional[str], number: Optional[int]) -> bool:
        if not name or not team or team == "unknown" or number is None:
            return False
        return self.roster.lookup(team, number) == name

    def update_team(self, track_id: int, team: str) -> None:
        tr = self.get(track_id)

        if self.strict:
            if team == "unknown":
                if tr.team is None:
                    tr.team = team
                return
            if tr.locked and tr.number is not None and not self._name_fits_team(tr.name, team, tr.number):
                self._clear_lock(tr)
                tr.team = team
                return
            tr.team_mismatch_streak = 0
            tr.team = team
            return

        # All mode: sticky while number hidden, but NEVER keep City name on a
        # Liverpool shirt (Fernando→Lovren). Need a few wrong-club frames so
        # brief colour flicker doesn't wipe a good lock.
        if tr.locked and tr.number is not None and team not in (None, "unknown"):
            if not self._name_fits_team(tr.name, team, tr.number):
                tr.team_mismatch_streak += 1
                tr.team = team
                if tr.team_mismatch_streak >= self.wrong_club_frames:
                    self._clear_lock(tr)
                    tr.team = team
                return
            tr.team_mismatch_streak = 0
            tr.team = team
            return

        if tr.locked:
            # unknown colour — keep name, don't thrash team.
            return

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
        # Shared numbers (#6 Lovren/Fernando) ALWAYS need a shirt team.
        if self._is_shared_number(number):
            if not team or team == "unknown":
                return None
            return self.roster.lookup(team, number)

        need_team = self.require_team or self.strict
        if need_team:
            if not team or team == "unknown":
                return None
            return self.roster.lookup(team, number)
        if team and team != "unknown":
            return self.roster.lookup(team, number)
        return self.roster.lookup(None, number)

    def _is_shared_number(self, number: int) -> bool:
        return len(self.roster.table().teams_with_number(number)) >= 2

    def _min_reads_for_number(
        self, number: int, base: int, team: Optional[str] = None
    ) -> int:
        need = base
        # Shared numbers need a known team + at least shared_number_min_reads
        # even in all mode (stops one bad City#6 lock riding onto a red shirt).
        if self._is_shared_number(number):
            need = max(need, self.shared_number_min_reads)
        if self.strict and 0 <= number <= 9:
            need = max(need, self.single_digit_min_reads)
        elif not self.strict and 0 <= number <= 9:
            # Mild guard everywhere for 23→3 style OCR splits.
            need = max(need, min(2, self.single_digit_min_reads))
        return need

    def _try_lock(self, tr: TrackIdentity, number: int, min_conf: float, min_reads: int) -> bool:
        need = self._min_reads_for_number(number, min_reads, tr.team)
        if self._count_number(tr.high_reads, number, min_conf) < need:
            return False
        name = self._resolve_name(tr.team, number)
        if not name:
            return False
        tr.locked = True
        tr.number = number
        tr.name = name
        return True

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
                if (
                    tr.team
                    and tr.team != "unknown"
                    and not self._name_fits_team(tr.name, tr.team, number)
                ):
                    self._clear_lock(tr)
                else:
                    return
            if tr.locked and confidence >= self.relock_confidence:
                tr.candidate_reads.append((number, confidence))
                need = self._min_reads_for_number(number, self.relock_min_reads, tr.team)
                if self._count_number(tr.candidate_reads, number, self.relock_confidence) >= need:
                    name = self._resolve_name(tr.team, number)
                    if name:
                        tr.number = number
                        tr.name = name
                        tr.candidate_reads.clear()
                        tr.high_reads.clear()
                return
            if tr.locked:
                return

        tr.high_reads.append((number, confidence))
        if confidence >= self.lock_confidence:
            if self._try_lock(tr, number, self.lock_confidence, self.lock_min_reads):
                return
        self._try_lock(tr, number, self.soft_lock_confidence, self.soft_lock_min_reads)

    @staticmethod
    def _count_number(reads: Deque[tuple[int, float]], number: int, min_conf: float) -> int:
        return sum(1 for n, c in reads if n == number and c >= min_conf)

    def label_for(self, track_id: int) -> Optional[str]:
        tr = self._tracks.get(track_id)
        if not (tr and tr.locked and tr.name):
            return None
        # Never draw a name the current shirt team cannot own.
        if tr.team and tr.team != "unknown" and tr.number is not None:
            if not self._name_fits_team(tr.name, tr.team, tr.number):
                return None
        return tr.name

    def apply_memory_lock(
        self,
        track_id: int,
        *,
        team: str,
        number: int,
        name: str,
    ) -> bool:
        if not team or team == "unknown" or not name:
            return False
        if not self._name_fits_team(name, team, number):
            return False
        tr = self.get(track_id)
        if tr.locked:
            return False
        tr.team = team
        tr.number = int(number)
        tr.name = name
        tr.locked = True
        tr.high_reads.clear()
        tr.candidate_reads.clear()
        tr.team_mismatch_streak = 0
        return True
