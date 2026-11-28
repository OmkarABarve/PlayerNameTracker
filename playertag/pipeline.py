"""End-to-end per-frame pipeline (OCR off the hot path)."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set

import numpy as np

from playertag.detect.filter import filter_player_detections
from playertag.detect.yolo import YoloPersonDetector
from playertag.focus.ball_hold import BallHold
from playertag.focus.near_ball import FocusHold, nearest_track_ids
from playertag.identity.voter import IdentityLock
from playertag.ocr.base import JerseyOcr
from playertag.ocr.paddle import build_ocr
from playertag.ocr.worker import OcrWorker
from playertag.roster.base import RosterProvider
from playertag.roster.file_roster import load_roster
from playertag.roster.mode_roster import ModeRoster
from playertag.scene import SceneCutDetector
from playertag.smooth.ema import EmaSmoother, LabelAnchor
from playertag.team.color_cluster import TeamClassifier
from playertag.track.byte_track import PlayerTracker
from playertag.types import DebugTrack, FrameResult


def _torso_crop(frame_bgr: np.ndarray, xyxy: np.ndarray) -> Optional[np.ndarray]:
    x1, y1, x2, y2 = [int(v) for v in xyxy]
    h = max(1, y2 - y1)
    w = max(1, x2 - x1)
    ty1 = y1 + int(0.12 * h)
    ty2 = y1 + int(0.55 * h)
    tx1 = x1 + int(0.18 * w)
    tx2 = x2 - int(0.18 * w)
    if ty2 <= ty1 or tx2 <= tx1:
        return None
    crop = frame_bgr[ty1:ty2, tx1:tx2]
    return crop if crop.size else None


class Pipeline:
    def __init__(self, cfg: Dict[str, Any], roster: Optional[RosterProvider] = None):
        self.cfg = cfg
        detect_cfg = cfg.get("detect", {})
        track_cfg = cfg.get("track", {})
        ocr_cfg = cfg.get("ocr", {})
        id_cfg = cfg.get("identity", {})
        team_cfg = cfg.get("team", {})
        scene_cfg = cfg.get("scene", {})
        label_cfg = cfg.get("label", {})
        roster_cfg = cfg.get("roster", {})
        focus_cfg = cfg.get("focus", {})

        if roster is None:
            roster = load_roster(
                roster_cfg.get("path", "fixtures/rosters/sample_roster.xlsx"),
                roster_cfg.get("statsbomb_path"),
                mode=str(roster_cfg.get("mode", "starting_xi")),
            )
        elif isinstance(roster, ModeRoster):
            roster.set_mode(str(roster_cfg.get("mode", roster.mode)))
        self.roster = roster

        self.focus_mode = self._normalize_focus_mode(focus_cfg.get("mode", "all"))
        self.near_ball_count = max(1, int(focus_cfg.get("near_ball_count", 5)))
        self.ball_hold = BallHold(
            hold_frames=int(focus_cfg.get("ball_hold_frames", 25)),
            ema_alpha=float(focus_cfg.get("ball_ema_alpha", 0.45)),
            max_box_area_frac=float(focus_cfg.get("ball_max_area_frac", 0.02)),
        )
        self.focus_hold = FocusHold(
            sticky_frames=int(focus_cfg.get("focus_sticky_frames", 12)),
        )

        self.detector = YoloPersonDetector(
            model_name=detect_cfg.get("model", "yolo11n.pt"),
            imgsz=int(detect_cfg.get("imgsz", 640)),
            conf=float(detect_cfg.get("conf", 0.35)),
            device=detect_cfg.get("device"),
            detect_ball=True,
            ball_conf=float(detect_cfg.get("ball_conf", 0.15)),
        )
        self.tracker = PlayerTracker(
            track_thresh=float(track_cfg.get("track_thresh", 0.25)),
            track_buffer=int(track_cfg.get("track_buffer", 30)),
            match_thresh=float(track_cfg.get("match_thresh", 0.8)),
        )
        self.team = TeamClassifier(
            kits=roster.kits(),
            outlier_lab_distance=float(team_cfg.get("outlier_lab_distance", 45.0)),
            swap=bool(team_cfg.get("swap", False)),
        )
        mismatch = int(id_cfg.get("team_mismatch_frames", 12))
        if self.focus_mode == "near_ball":
            # Crowded duals near the ball swap tracks more often — drop bad locks faster.
            mismatch = int(id_cfg.get("near_ball_team_mismatch_frames", min(mismatch, 5)))
        self.identity = IdentityLock(
            roster,
            lock_confidence=float(id_cfg.get("lock_confidence", 0.92)),
            lock_min_reads=int(id_cfg.get("lock_min_reads", 1)),
            soft_lock_confidence=float(id_cfg.get("soft_lock_confidence", 0.75)),
            soft_lock_min_reads=int(id_cfg.get("soft_lock_min_reads", 3)),
            relock_confidence=float(id_cfg.get("relock_confidence", 0.85)),
            relock_min_reads=int(id_cfg.get("relock_min_reads", 4)),
            min_confidence=float(ocr_cfg.get("min_confidence", 0.45)),
            team_mismatch_frames=mismatch,
            require_team=bool(id_cfg.get("require_team", True)),
            single_digit_min_reads=int(id_cfg.get("single_digit_min_reads", 2)),
        )
        self.smoother = EmaSmoother(
            alpha=float(label_cfg.get("ema_alpha", 0.35)),
            position=str(label_cfg.get("position", "above")),
        )
        self.scene = SceneCutDetector(
            threshold=float(scene_cfg.get("threshold", 0.45)),
            downscale=int(scene_cfg.get("downscale", 64)),
        )

        ocr: JerseyOcr = build_ocr(
            str(ocr_cfg.get("backend", "easyocr")),
            gpu=bool(ocr_cfg.get("gpu", True)),
            upscale=float(ocr_cfg.get("upscale", 2.5)),
        )
        self.ocr_worker = OcrWorker(ocr)
        self.every_n = int(ocr_cfg.get("every_n_frames", 8))
        self.locked_every_n = int(ocr_cfg.get("locked_every_n_frames", 45))
        self.max_per_frame = int(ocr_cfg.get("max_per_frame", 2))

        self._frame_index = 0
        self._fps = 0.0
        self._ema_dt = None

        self._detect_cfg = detect_cfg

    @staticmethod
    def _normalize_focus_mode(mode: object) -> str:
        text = str(mode or "all").strip().lower().replace("-", "_")
        if text in {"near_ball", "nearball", "ball", "around_ball"}:
            return "near_ball"
        return "all"

    def close(self) -> None:
        self.ocr_worker.stop()

    def toggle_team_swap(self) -> bool:
        self.team.set_swap(not self.team.swap)
        return self.team.swap

    def set_label_position(self, position: str) -> str:
        self.smoother.set_position(position)
        return self.smoother.position

    def set_roster_mode(self, mode: str) -> str:
        if isinstance(self.roster, ModeRoster):
            new_mode = self.roster.set_mode(mode)
            self.identity.reset()
            return new_mode
        return "squad"

    def toggle_roster_mode(self) -> str:
        if isinstance(self.roster, ModeRoster):
            return self.set_roster_mode(
                "squad" if self.roster.mode == "starting_xi" else "starting_xi"
            )
        return "squad"

    def roster_mode(self) -> str:
        if isinstance(self.roster, ModeRoster):
            return self.roster.mode
        return "squad"

    def set_focus_mode(self, mode: str) -> str:
        self.focus_mode = self._normalize_focus_mode(mode)
        id_cfg = self.cfg.get("identity", {})
        base = int(id_cfg.get("team_mismatch_frames", 12))
        if self.focus_mode == "near_ball":
            self.identity.set_team_mismatch_frames(
                int(id_cfg.get("near_ball_team_mismatch_frames", min(base, 5)))
            )
        else:
            self.identity.set_team_mismatch_frames(base)
        return self.focus_mode

    def toggle_focus_mode(self) -> str:
        return self.set_focus_mode("all" if self.focus_mode == "near_ball" else "near_ball")

    def set_near_ball_count(self, count: int) -> int:
        self.near_ball_count = max(1, int(count))
        return self.near_ball_count

    def _on_scene_cut(self) -> None:
        self.tracker.reset()
        self.identity.reset()
        self.smoother.reset()
        self.team.reset_binding()
        self.ball_hold.reset()
        self.focus_hold.reset()

    def process(self, frame_bgr: np.ndarray) -> FrameResult:
        t0 = time.perf_counter()
        scene_cut = self.scene.update(frame_bgr)
        if scene_cut:
            self._on_scene_cut()

        bundle = self.detector.detect_bundle(frame_bgr)
        detections = filter_player_detections(
            frame_bgr,
            bundle.persons,
            min_box_area=int(self._detect_cfg.get("min_box_area", 800)),
            grass_hue_low=int(self._detect_cfg.get("grass_hue_low", 35)),
            grass_hue_high=int(self._detect_cfg.get("grass_hue_high", 95)),
            grass_sat_min=int(self._detect_cfg.get("grass_sat_min", 40)),
            grass_ratio_min=float(self._detect_cfg.get("grass_ratio_min", 0.25)),
        )
        tracked = self.tracker.update(detections)
        fh, fw = frame_bgr.shape[:2]
        ball_xyxy = self.ball_hold.update(bundle.ball, fw, fh)

        for res in self.ocr_worker.poll():
            self.identity.observe_ocr(res.track_id, res.text, res.confidence)

        labels: List[LabelAnchor] = []
        debug_tracks: List[DebugTrack] = []
        live_ids: Set[int] = set()
        ocr_submitted = 0
        focus_ids: Optional[Set[int]] = None

        if len(tracked) > 0 and tracked.tracker_id is not None:
            track_ids = [int(t) for t in tracked.tracker_id]
            live_now = set(track_ids)
            if self.focus_mode == "near_ball":
                raw_focus = nearest_track_ids(
                    track_ids,
                    tracked.xyxy,
                    ball_xyxy,
                    self.near_ball_count,
                )
                focus_ids = self.focus_hold.update(raw_focus, live_now)
            else:
                self.focus_hold.reset()

            teams = self.team.classify_tracks(frame_bgr, tracked.xyxy)
            for i, track_id in enumerate(track_ids):
                live_ids.add(track_id)
                team = teams[i] if i < len(teams) else "unknown"
                self.identity.update_team(track_id, team)
                tr = self.identity.get(track_id)
                xyxy = tracked.xyxy[i]
                in_focus = focus_ids is None or track_id in focus_ids

                # Schedule OCR — in near-ball mode, only for players near the ball.
                should = False
                if in_focus:
                    if tr.locked:
                        should = (
                            self._frame_index % self.locked_every_n
                            == track_id % max(1, self.locked_every_n)
                        )
                    else:
                        should = (
                            self._frame_index % self.every_n
                            == track_id % max(1, self.every_n)
                        )
                if (
                    should
                    and ocr_submitted < self.max_per_frame
                    and not self.ocr_worker.is_pending(track_id)
                ):
                    crop = _torso_crop(frame_bgr, xyxy)
                    if crop is not None and self.ocr_worker.submit(track_id, crop, self._frame_index):
                        ocr_submitted += 1

                name = self.identity.label_for(track_id) if in_focus else None
                if name:
                    labels.append(self.smoother.update(track_id, xyxy, name))

                debug_tracks.append(
                    DebugTrack(
                        track_id=track_id,
                        xyxy=(float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])),
                        team=team,
                        number=tr.number,
                        name=tr.name if in_focus else None,
                        ocr_conf=tr.last_ocr_conf,
                        locked=tr.locked,
                    )
                )

        self.identity.prune(live_ids)
        self.smoother.prune(live_ids)

        dt = time.perf_counter() - t0
        if self._ema_dt is None:
            self._ema_dt = dt
        else:
            self._ema_dt = 0.2 * dt + 0.8 * self._ema_dt
        self._fps = 1.0 / max(self._ema_dt, 1e-6)
        result = FrameResult(
            frame_bgr=frame_bgr,
            labels=labels,
            debug_tracks=debug_tracks,
            fps=self._fps,
            frame_index=self._frame_index,
            scene_cut=scene_cut,
            ball_xyxy=ball_xyxy,
            focus_mode=self.focus_mode,
        )
        self._frame_index += 1
        return result
