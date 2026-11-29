"""
Appearance memory (opt-in): remember locked players' look so a pan-away
re-attach does not need OCR again.

Keyed by stable roster identity (team + number + name), not ByteTrack id.
Uses compact multi-region HSV embeddings — ~22 players is tiny in RAM/CPU.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

import cv2
import numpy as np


def player_crop(frame_bgr: np.ndarray, xyxy: np.ndarray) -> Optional[np.ndarray]:
    """Full-body crop with a little padding for appearance features."""
    h, w = frame_bgr.shape[:2]
    x1, y1, x2, y2 = [int(v) for v in xyxy]
    bw = max(1, x2 - x1)
    bh = max(1, y2 - y1)
    pad_x = int(0.05 * bw)
    pad_y = int(0.03 * bh)
    x1 = max(0, x1 - pad_x)
    y1 = max(0, y1 - pad_y)
    x2 = min(w, x2 + pad_x)
    y2 = min(h, y2 + pad_y)
    if x2 <= x1 or y2 <= y1:
        return None
    crop = frame_bgr[y1:y2, x1:x2]
    return crop if crop.size else None


def extract_appearance_feature(
    crop_bgr: np.ndarray,
    *,
    out_w: int = 64,
    out_h: int = 128,
    h_bins: int = 12,
    s_bins: int = 6,
    v_bins: int = 4,
) -> Optional[np.ndarray]:
    """
    L2-normalized multi-region HSV histogram embedding.

    No extra ML deps; cheap enough to run on every unlabeled track.
    """
    if crop_bgr is None or crop_bgr.size == 0:
        return None
    resized = cv2.resize(crop_bgr, (out_w, out_h), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    parts: List[np.ndarray] = []
    # 2x3 grid over the body (ignore bottom feet strip slightly via grid).
    rows, cols = 3, 2
    rh = out_h // rows
    rw = out_w // cols
    for r in range(rows):
        for c in range(cols):
            y0, y1 = r * rh, (r + 1) * rh if r < rows - 1 else out_h
            x0, x1 = c * rw, (c + 1) * rw if c < cols - 1 else out_w
            tile = hsv[y0:y1, x0:x1]
            hist = cv2.calcHist(
                [tile],
                [0, 1, 2],
                None,
                [h_bins, s_bins, v_bins],
                [0, 180, 0, 256, 0, 256],
            )
            hist = hist.flatten().astype(np.float32)
            s = float(hist.sum())
            if s > 0:
                hist /= s
            parts.append(hist)

    aspect = np.array([out_h / max(out_w, 1)], dtype=np.float32)
    feat = np.concatenate(parts + [aspect])
    norm = float(np.linalg.norm(feat))
    if norm < 1e-8:
        return None
    return feat / norm


@dataclass
class MemoryHit:
    team: str
    number: int
    name: str
    score: float


@dataclass
class _GalleryEntry:
    team: str
    number: int
    name: str
    prototype: np.ndarray
    samples: int = 1
    last_frame: int = 0


@dataclass
class AppearanceMemory:
    """
    Match-level gallery of player appearance prototypes.

    Disabled path: leave Pipeline.memory as None — no calls into this class.
    """

    match_threshold: float = 0.78
    margin: float = 0.04
    ema_alpha: float = 0.25
    max_players: int = 28
    max_samples_per_player: int = 12
    store_every_n: int = 15
    match_min_crop_area: int = 1200
    _entries: Dict[Tuple[str, int], _GalleryEntry] = field(default_factory=dict)

    def reset(self) -> None:
        self._entries.clear()

    def size(self) -> int:
        return len(self._entries)

    def remember(
        self,
        feature: np.ndarray,
        *,
        team: str,
        number: int,
        name: str,
        frame_index: int,
    ) -> None:
        if not team or team == "unknown" or number is None or not name:
            return
        key = (team, int(number))
        entry = self._entries.get(key)
        if entry is None:
            if len(self._entries) >= self.max_players:
                # Drop the oldest sample if gallery is full.
                oldest = min(self._entries.values(), key=lambda e: e.last_frame)
                del self._entries[(oldest.team, oldest.number)]
            self._entries[key] = _GalleryEntry(
                team=team,
                number=int(number),
                name=name,
                prototype=feature.astype(np.float32).copy(),
                samples=1,
                last_frame=frame_index,
            )
            return

        # Same jersey slot should keep one name; ignore conflicting remember.
        if entry.name != name:
            return
        a = float(self.ema_alpha)
        entry.prototype = (1.0 - a) * entry.prototype + a * feature.astype(np.float32)
        nrm = float(np.linalg.norm(entry.prototype))
        if nrm > 1e-8:
            entry.prototype /= nrm
        entry.samples = min(self.max_samples_per_player, entry.samples + 1)
        entry.last_frame = frame_index

    def match(
        self,
        feature: np.ndarray,
        *,
        team: Optional[str],
        exclude_names: Optional[Set[str]] = None,
    ) -> Optional[MemoryHit]:
        if not self._entries:
            return None
        exclude = exclude_names or set()
        candidates: List[_GalleryEntry] = []
        for entry in self._entries.values():
            if entry.name in exclude:
                continue
            if team and team != "unknown" and entry.team != team:
                continue
            candidates.append(entry)
        if not candidates:
            return None

        scores = [
            float(np.dot(feature, entry.prototype))
            for entry in candidates
        ]
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        best_i = order[0]
        best = scores[best_i]
        second = scores[order[1]] if len(order) > 1 else -1.0
        if best < self.match_threshold:
            return None
        if second >= 0 and (best - second) < self.margin:
            return None
        hit = candidates[best_i]
        return MemoryHit(team=hit.team, number=hit.number, name=hit.name, score=best)

    def names(self) -> List[str]:
        return [e.name for e in self._entries.values()]
