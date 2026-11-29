"""End-to-end per-frame pipeline (OCR off the hot path)."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from playertag.detect.filter import filter_player_detections
from playertag.detect.yolo import YoloPersonDetector
from playertag.focus.ball_hold import BallHold
from playertag.focus.near_ball import FocusHold, nearest_track_ids
from playertag.identity.appearance_memory import (
    AppearanceMemory,
    extract_appearance_feature,
    player_crop,
)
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
    """Crop the jersey-number band (upper/mid back), not the full body."""
    x1, y1, x2, y2 = [int(v) for v in xyxy]
    h = max(1, y2 - y1)
    w = max(1, x2 - x1)
    # Slightly taller than before — numbers sit mid-back on many kits.
    ty1 = y1 + int(0.10 * h)
    ty2 = y1 + int(0.62 * h)
    tx1 = x1 + int(0.15 * w)
    tx2 = x2 - int(0.15 * w)
    if ty2 <= ty1 or tx2 <= tx1:
        return None
    crop = frame_bgr[ty1:ty2, tx1:tx2]
    return crop if crop.size else None


def _box_center(xyxy: np.ndarray) -> Tuple[float, float]:
    return (float(xyxy[0] + xyxy[2]) * 0.5, float(xyxy[1] + xyxy[3]) * 0.5)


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
        memory_cfg = cfg.get("memory", {})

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
        # Near-ball uses stricter identity; all mode matches pre-near_ball recognition.
        near_ball = self.focus_mode == "near_ball"
        mismatch = int(id_cfg.get("team_mismatch_frames", 12))
        if near_ball:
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
            require_team=bool(id_cfg.get("require_team", False)),
            single_digit_min_reads=int(id_cfg.get("single_digit_min_reads", 2)),
            shared_number_min_reads=int(id_cfg.get("shared_number_min_reads", 2)),
            strict=near_ball,
            handoff_frames=int(id_cfg.get("handoff_frames", 60)),
            handoff_max_dist=float(id_cfg.get("handoff_max_dist", 110.0)),
            wrong_club_frames=int(id_cfg.get("wrong_club_frames", 3)),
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
        # Skip OCR on postage-stamp boxes — EasyOCR never reads them and just
        # burns the queue while track IDs flip.
        self.ocr_min_crop_area = int(ocr_cfg.get("min_crop_area", 700))
        self.ocr_remap_max_dist = float(ocr_cfg.get("remap_max_dist", 120.0))

        # Opt-in appearance memory. When disabled, self.memory stays None and
        # process() never touches the gallery — zero behavior change.
        self.memory_enabled = bool(memory_cfg.get("enabled", False))
        self.memory_clear_on_scene_cut = bool(memory_cfg.get("clear_on_scene_cut", False))
        self.memory: Optional[AppearanceMemory] = None
        if self.memory_enabled:
            self.memory = AppearanceMemory(
                match_threshold=float(memory_cfg.get("match_threshold", 0.78)),
                margin=float(memory_cfg.get("margin", 0.04)),
                ema_alpha=float(memory_cfg.get("ema_alpha", 0.25)),
                max_players=int(memory_cfg.get("max_players", 28)),
                max_samples_per_player=int(memory_cfg.get("max_samples_per_player", 12)),
                store_every_n=int(memory_cfg.get("store_every_n", 15)),
                match_min_crop_area=int(memory_cfg.get("match_min_crop_area", 1200)),
            )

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
            if self.memory is not None:
                self.memory.reset()
            return new_mode
        return "squad"

    def set_memory_enabled(self, enabled: bool) -> bool:
        """Toggle appearance memory at runtime. Off → gallery discarded."""
        enabled = bool(enabled)
        self.memory_enabled = enabled
        self.cfg.setdefault("memory", {})["enabled"] = enabled
        if not enabled:
            self.memory = None
            return False
        if self.memory is None:
            memory_cfg = self.cfg.get("memory", {})
            self.memory = AppearanceMemory(
                match_threshold=float(memory_cfg.get("match_threshold", 0.78)),
                margin=float(memory_cfg.get("margin", 0.04)),
                ema_alpha=float(memory_cfg.get("ema_alpha", 0.25)),
                max_players=int(memory_cfg.get("max_players", 28)),
                max_samples_per_player=int(memory_cfg.get("max_samples_per_player", 12)),
                store_every_n=int(memory_cfg.get("store_every_n", 15)),
                match_min_crop_area=int(memory_cfg.get("match_min_crop_area", 1200)),
            )
        return True

    def toggle_memory(self) -> bool:
        return self.set_memory_enabled(not self.memory_enabled)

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
        near_ball = self.focus_mode == "near_ball"
        self.identity.set_strict(near_ball)
        if near_ball:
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
        # Keep look gallery across pans by default; optional wipe for ads/kickoff.
        if self.memory is not None and self.memory_clear_on_scene_cut:
            self.memory.reset()

    def _apply_ocr_results(
        self,
        live_ids: Set[int],
        centers: Dict[int, Tuple[float, float]],
    ) -> None:
        """
        Apply OCR hits to live tracks.

        EasyOCR is slow; ByteTrack IDs often change before the result returns.
        If the original track_id is gone, reattach by nearest player center.
        """
        for res in self.ocr_worker.poll():
            tid = int(res.track_id)
            if tid in live_ids:
                self.identity.observe_ocr(tid, res.text, res.confidence)
                continue
            # Track died — find who is standing where the crop came from.
            if not centers or res.cx == 0.0 and res.cy == 0.0:
                continue
            best_id = None
            best_d = self.ocr_remap_max_dist
            for live_id, (cx, cy) in centers.items():
                d = ((cx - res.cx) ** 2 + (cy - res.cy) ** 2) ** 0.5
                if d < best_d:
                    best_d = d
                    best_id = live_id
            if best_id is not None:
                self.identity.observe_ocr(best_id, res.text, res.confidence)

    def _try_memory_attach(
        self,
        frame_bgr: np.ndarray,
        track_id: int,
        xyxy: np.ndarray,
        team: str,
        claimed_names: Set[str],
    ) -> bool:
        """Re-attach a name from appearance memory. No-op if memory is off."""
        if self.memory is None:
            return False
        tr = self.identity.get(track_id)
        if tr.locked:
            return False
        crop = player_crop(frame_bgr, xyxy)
        if crop is None:
            return False
        if crop.shape[0] * crop.shape[1] < self.memory.match_min_crop_area:
            return False
        feat = extract_appearance_feature(crop)
        if feat is None:
            return False
        hit = self.memory.match(feat, team=team, exclude_names=claimed_names)
        if hit is None:
            return False
        ok = self.identity.apply_memory_lock(
            track_id, team=hit.team, number=hit.number, name=hit.name
        )
        if ok:
            claimed_names.add(hit.name)
        return ok

    def _maybe_remember(
        self,
        frame_bgr: np.ndarray,
        track_id: int,
        xyxy: np.ndarray,
        team: str,
        number: Optional[int],
        name: Optional[str],
    ) -> None:
        if self.memory is None or not name or number is None:
            return
        if not team or team == "unknown":
            return
        # Throttle writes per track so memory stays cheap.
        store_n = max(1, self.memory.store_every_n)
        if self._frame_index % store_n != track_id % store_n:
            return
        crop = player_crop(frame_bgr, xyxy)
        if crop is None:
            return
        feat = extract_appearance_feature(crop)
        if feat is None:
            return
        self.memory.remember(
            feat,
            team=team,
            number=int(number),
            name=name,
            frame_index=self._frame_index,
        )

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

        labels: List[LabelAnchor] = []
        debug_tracks: List[DebugTrack] = []
        live_ids: Set[int] = set()
        ocr_submitted = 0
        focus_ids: Optional[Set[int]] = None
        centers: Dict[int, Tuple[float, float]] = {}

        if len(tracked) > 0 and tracked.tracker_id is not None:
            track_ids = [int(t) for t in tracked.tracker_id]
            live_now = set(track_ids)
            for i, tid in enumerate(track_ids):
                centers[tid] = _box_center(tracked.xyxy[i])

            # Reattach OCR by position if ByteTrack id flipped while EasyOCR ran.
            self._apply_ocr_results(live_now, centers)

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
            claimed_names: Set[str] = set()

            for i, track_id in enumerate(track_ids):
                live_ids.add(track_id)
                team = teams[i] if i < len(teams) else "unknown"
                xyxy = tracked.xyxy[i]
                cx, cy = centers.get(track_id, _box_center(xyxy))
                self.identity.set_anchor(track_id, cx, cy)
                self.identity.update_team(track_id, team)

            # Reattach names from previous track-ids before we draw labels.
            self.identity.reattach_handoffs(centers, claimed_names=claimed_names)

            for i, track_id in enumerate(track_ids):
                team = teams[i] if i < len(teams) else "unknown"
                xyxy = tracked.xyxy[i]
                tr = self.identity.get(track_id)
                in_focus = focus_ids is None or track_id in focus_ids

                if self.memory is not None and not tr.locked:
                    self._try_memory_attach(
                        frame_bgr, track_id, xyxy, team, claimed_names
                    )
                    tr = self.identity.get(track_id)

                # Pre-near_ball OCR schedule: simple round-robin, all mode = everyone.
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
                    if crop is not None:
                        cx, cy = centers.get(track_id, _box_center(xyxy))
                        if self.ocr_worker.submit(
                            track_id, crop, self._frame_index, cx=cx, cy=cy
                        ):
                            ocr_submitted += 1

                name = self.identity.label_for(track_id) if in_focus else None
                if name:
                    labels.append(self.smoother.update(track_id, xyxy, name))
                    claimed_names.add(name)
                    if self.memory is not None and tr.locked:
                        self._maybe_remember(
                            frame_bgr, track_id, xyxy, team, tr.number, tr.name
                        )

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
        else:
            for res in self.ocr_worker.poll():
                self.identity.observe_ocr(res.track_id, res.text, res.confidence)

        # Keep locked names across brief ByteTrack id flips (why labels "didn't stick").
        claimed_now = {a.name for a in labels}
        self.identity.prune_with_handoff(live_ids, centers, claimed_names=claimed_now)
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
