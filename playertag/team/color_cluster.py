"""Shirt-colour clustering bound to roster jersey colors."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from sklearn.cluster import KMeans

from playertag.roster.base import TeamKit

UNKNOWN = "unknown"


def _rgb_to_lab(rgb: Tuple[int, int, int]) -> np.ndarray:
    arr = np.uint8([[list(rgb)]])
    # OpenCV expects BGR for cvtColor from BGR; convert RGB->BGR first.
    bgr = arr[:, :, ::-1]
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)[0, 0]
    return lab


def _lab_dist(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


def torso_median_bgr(frame_bgr: np.ndarray, xyxy: Sequence[float]) -> Optional[np.ndarray]:
    x1, y1, x2, y2 = [int(v) for v in xyxy]
    h = max(1, y2 - y1)
    w = max(1, x2 - x1)
    # Skip head (~15%) and shorts (~45% from bottom of torso band).
    ty1 = y1 + int(0.15 * h)
    ty2 = y1 + int(0.55 * h)
    tx1 = x1 + int(0.20 * w)
    tx2 = x2 - int(0.20 * w)
    if ty2 <= ty1 or tx2 <= tx1:
        return None
    crop = frame_bgr[ty1:ty2, tx1:tx2]
    if crop.size == 0:
        return None
    return np.median(crop.reshape(-1, 3), axis=0)


class TeamClassifier:
    def __init__(
        self,
        kits: Dict[str, TeamKit],
        outlier_lab_distance: float = 45.0,
        swap: bool = False,
    ):
        self.kits = kits
        self.outlier_lab_distance = outlier_lab_distance
        self.swap = swap
        self._team_names: List[str] = sorted(kits.keys())[:2]
        self._binding: Dict[int, str] = {}  # cluster_id -> team
        self._centroids_lab: Optional[np.ndarray] = None

    def set_swap(self, swap: bool) -> None:
        self.swap = swap
        if self._binding and len(self._team_names) == 2:
            a, b = self._team_names
            self._binding = {0: b if self._binding.get(0) == a else a, 1: a if self._binding.get(1) == b else b}

    def reset_binding(self) -> None:
        """Clear cluster assignment; next update rebinds from sheet colors."""
        self._binding = {}
        self._centroids_lab = None

    def _sheet_labs(self) -> Dict[str, np.ndarray]:
        return {name: _rgb_to_lab(kit.jersey_color) for name, kit in self.kits.items()}

    def _gk_labs(self) -> Dict[str, np.ndarray]:
        out: Dict[str, np.ndarray] = {}
        for name, kit in self.kits.items():
            if kit.gk_color is not None:
                out[name] = _rgb_to_lab(kit.gk_color)
        return out

    def _bind_centroids(self, centroids_bgr: np.ndarray) -> None:
        sheet = self._sheet_labs()
        teams = list(self._team_names)
        if len(teams) < 2 or len(centroids_bgr) < 2:
            return
        cents_lab = np.array(
            [_rgb_to_lab((int(c[2]), int(c[1]), int(c[0]))) for c in centroids_bgr]
        )
        # Assign each centroid to nearest sheet team, preferring a permutation.
        d00 = _lab_dist(cents_lab[0], sheet[teams[0]])
        d01 = _lab_dist(cents_lab[0], sheet[teams[1]])
        d10 = _lab_dist(cents_lab[1], sheet[teams[0]])
        d11 = _lab_dist(cents_lab[1], sheet[teams[1]])
        if d00 + d11 <= d01 + d10:
            binding = {0: teams[0], 1: teams[1]}
        else:
            binding = {0: teams[1], 1: teams[0]}
        if self.swap:
            binding = {0: binding[1], 1: binding[0]}
        self._binding = binding
        self._centroids_lab = cents_lab

    def classify_colors(self, colors_bgr: List[Optional[np.ndarray]]) -> List[str]:
        valid_idx = [i for i, c in enumerate(colors_bgr) if c is not None]
        labels = [UNKNOWN] * len(colors_bgr)
        if len(valid_idx) < 2 or len(self._team_names) < 2:
            # Fall back to nearest sheet / gk color.
            return [self._classify_single(c) for c in colors_bgr]

        X = np.stack([colors_bgr[i] for i in valid_idx], axis=0)
        kmeans = KMeans(n_clusters=2, n_init=10, random_state=0)
        cluster_ids = kmeans.fit_predict(X)
        if not self._binding:
            self._bind_centroids(kmeans.cluster_centers_)
        else:
            # Keep binding stable; optionally refresh centroids for distance checks.
            self._centroids_lab = np.array(
                [_rgb_to_lab((int(c[2]), int(c[1]), int(c[0]))) for c in kmeans.cluster_centers_]
            )

        gk_labs = self._gk_labs()
        sheet_labs = self._sheet_labs()
        for local_i, global_i in enumerate(valid_idx):
            cid = int(cluster_ids[local_i])
            color = colors_bgr[global_i]
            assert color is not None
            lab = _rgb_to_lab((int(color[2]), int(color[1]), int(color[0])))
            # Distance to assigned centroid.
            if self._centroids_lab is not None:
                dist = _lab_dist(lab, self._centroids_lab[cid])
            else:
                dist = 0.0
            if dist > self.outlier_lab_distance:
                # Try GK colors, else unknown.
                best_team = None
                best_d = 1e9
                for team, gk_lab in gk_labs.items():
                    d = _lab_dist(lab, gk_lab)
                    if d < best_d:
                        best_d = d
                        best_team = team
                if best_team is not None and best_d < self.outlier_lab_distance:
                    labels[global_i] = best_team
                else:
                    labels[global_i] = UNKNOWN
            else:
                labels[global_i] = self._binding.get(cid, UNKNOWN)

        # Fill any remaining Nones via nearest sheet.
        for i, c in enumerate(colors_bgr):
            if labels[i] == UNKNOWN and c is not None and i not in valid_idx:
                labels[i] = self._classify_single(c)
        return labels

    def _classify_single(self, color_bgr: Optional[np.ndarray]) -> str:
        if color_bgr is None or not self.kits:
            return UNKNOWN
        lab = _rgb_to_lab((int(color_bgr[2]), int(color_bgr[1]), int(color_bgr[0])))
        best_team = UNKNOWN
        best_d = 1e9
        for team, kit in self.kits.items():
            d = _lab_dist(lab, _rgb_to_lab(kit.jersey_color))
            if d < best_d:
                best_d = d
                best_team = team
            if kit.gk_color is not None:
                dg = _lab_dist(lab, _rgb_to_lab(kit.gk_color))
                if dg < best_d:
                    best_d = dg
                    best_team = team
        if best_d > self.outlier_lab_distance:
            return UNKNOWN
        return best_team

    def classify_tracks(
        self,
        frame_bgr: np.ndarray,
        xyxy: np.ndarray,
    ) -> List[str]:
        colors = [torso_median_bgr(frame_bgr, box) for box in xyxy]
        return self.classify_colors(colors)
