"""PyQt video shell + worker thread."""

from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Any, Dict

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import QLabel, QMainWindow, QVBoxLayout, QWidget

from playertag.capture.video_file import VideoFileSource
from playertag.pipeline import Pipeline
from playertag.render.debug import draw_debug
from playertag.render.overlay import OverlayWindow
from playertag.types import FrameResult


class VideoWidget(QLabel):
    def __init__(self) -> None:
        super().__init__()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background-color: #000;")
        self.setMinimumSize(640, 360)

    def show_bgr(self, frame_bgr: np.ndarray) -> None:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        bytes_per_line = ch * w
        image = QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
        pix = QPixmap.fromImage(image)
        self.setPixmap(
            pix.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )


class PipelineWorker(threading.Thread):
    def __init__(
        self,
        cfg: Dict[str, Any],
        out_queue: queue.Queue,
        control: Dict[str, Any],
    ):
        super().__init__(name="pipeline-worker", daemon=True)
        self.cfg = cfg
        self.out_queue = out_queue
        self.control = control
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        video_path = Path(self.cfg["video"]["path"])
        if not video_path.exists():
            # Push a blank error frame once.
            blank = np.zeros((720, 1280, 3), dtype=np.uint8)
            cv2.putText(
                blank,
                f"Video not found: {video_path}",
                (40, 360),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 0, 255),
                2,
            )
            self._push(FrameResult(frame_bgr=blank, fps=0.0))
            return

        source = VideoFileSource(video_path)
        pipeline = Pipeline(self.cfg)
        target_fps = source.fps or 25.0
        frame_period = 1.0 / target_fps
        drop_late = bool(self.cfg.get("video", {}).get("drop_late_frames", True))
        next_t = time.perf_counter()

        try:
            while not self._stop_event.is_set():
                if self.control.get("paused"):
                    time.sleep(0.05)
                    continue
                seek_to = self.control.pop("seek", None)
                if seek_to is not None:
                    source.seek(int(seek_to))

                if self.control.pop("swap_teams", False):
                    pipeline.toggle_team_swap()

                position = self.control.pop("label_position", None)
                if position is not None:
                    pipeline.set_label_position(str(position))

                roster_mode = self.control.pop("roster_mode", None)
                if roster_mode is not None:
                    applied = pipeline.set_roster_mode(str(roster_mode))
                    self.control["roster_mode_active"] = applied

                focus_mode = self.control.pop("focus_mode", None)
                if focus_mode is not None:
                    applied_focus = pipeline.set_focus_mode(str(focus_mode))
                    self.control["focus_mode_active"] = applied_focus

                near_ball_count = self.control.pop("near_ball_count", None)
                if near_ball_count is not None:
                    pipeline.set_near_ball_count(int(near_ball_count))

                memory_enabled = self.control.pop("memory_enabled", None)
                if memory_enabled is not None:
                    applied_mem = pipeline.set_memory_enabled(bool(memory_enabled))
                    self.control["memory_enabled_active"] = applied_mem

                ok, frame = source.read()
                if not ok or frame is None:
                    break

                # Drop late frames to stay realtime.
                now = time.perf_counter()
                if drop_late and now > next_t + frame_period:
                    next_t = now
                    # Still process this latest frame; skip pacing catch-up.
                result = pipeline.process(frame)
                self._push(result)

                next_t += frame_period
                sleep_for = next_t - time.perf_counter()
                if sleep_for > 0:
                    time.sleep(sleep_for)
                else:
                    next_t = time.perf_counter()
        finally:
            pipeline.close()
            source.release()

    def _push(self, result: FrameResult) -> None:
        try:
            while True:
                self.out_queue.get_nowait()
        except queue.Empty:
            pass
        try:
            self.out_queue.put_nowait(result)
        except queue.Full:
            pass


class MainWindow(QMainWindow):
    def __init__(self, cfg: Dict[str, Any]):
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle(cfg.get("ui", {}).get("window_title", "PlayerTag"))
        ui_cfg = cfg.get("ui", {})
        # `debug: true` turns both marks on, for older configs.
        debug_on = bool(ui_cfg.get("debug", False))
        self.show_boxes = bool(ui_cfg.get("show_boxes", debug_on))
        self.show_team_labels = bool(ui_cfg.get("show_team_labels", debug_on))

        central = QWidget()
        layout = QVBoxLayout(central)
        self.video = VideoWidget()
        layout.addWidget(self.video)
        self.setCentralWidget(central)
        self.resize(1280, 720)

        label_cfg = cfg.get("label", {})
        roster_cfg = cfg.get("roster", {})
        focus_cfg = cfg.get("focus", {})
        self.label_position = (
            "below" if str(label_cfg.get("position", "above")).lower() == "below" else "above"
        )
        self.font_px = max(4, int(label_cfg.get("font_px", 8)))
        self.roster_mode = str(roster_cfg.get("mode", "starting_xi")).strip().lower()
        if self.roster_mode not in {"starting_xi", "squad"}:
            self.roster_mode = "starting_xi"
        self.focus_mode = str(focus_cfg.get("mode", "all")).strip().lower().replace("-", "_")
        if self.focus_mode not in {"all", "near_ball"}:
            self.focus_mode = "all"
        self.near_ball_count = max(1, int(focus_cfg.get("near_ball_count", 5)))
        memory_cfg = cfg.get("memory", {})
        self.memory_enabled = bool(memory_cfg.get("enabled", False))
        self.overlay = OverlayWindow(
            opacity=float(label_cfg.get("opacity", 0.72)),
            font_px=self.font_px,
        )
        self.overlay.show()

        self.out_queue: queue.Queue = queue.Queue(maxsize=1)
        self.control: Dict[str, Any] = {
            "paused": False,
            "label_position": self.label_position,
            "roster_mode": self.roster_mode,
            "focus_mode": self.focus_mode,
            "near_ball_count": self.near_ball_count,
            "memory_enabled": self.memory_enabled,
        }
        self.worker = PipelineWorker(cfg, self.out_queue, self.control)
        self.worker.start()
        self._refresh_title()

        self._frame_size = (1280, 720)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start(16)

        QShortcut(QKeySequence("Space"), self, activated=self._toggle_pause)
        QShortcut(QKeySequence("D"), self, activated=self._toggle_debug)
        QShortcut(QKeySequence("S"), self, activated=self._swap_teams)
        QShortcut(QKeySequence("P"), self, activated=self._toggle_label_position)
        QShortcut(QKeySequence("X"), self, activated=self._toggle_roster_mode)
        QShortcut(QKeySequence("B"), self, activated=self._toggle_focus_mode)
        QShortcut(QKeySequence("M"), self, activated=self._toggle_memory)
        QShortcut(QKeySequence("]"), self, activated=self._font_bigger)
        QShortcut(QKeySequence("["), self, activated=self._font_smaller)
        QShortcut(QKeySequence("Q"), self, activated=self.close)
        QShortcut(QKeySequence("Esc"), self, activated=self.close)

    def _toggle_pause(self) -> None:
        self.control["paused"] = not self.control.get("paused", False)

    def _toggle_debug(self) -> None:
        show = not (self.show_boxes or self.show_team_labels)
        self.show_boxes = show
        self.show_team_labels = show

    def _swap_teams(self) -> None:
        self.control["swap_teams"] = True

    def _toggle_label_position(self) -> None:
        self.label_position = "below" if self.label_position == "above" else "above"
        self.control["label_position"] = self.label_position
        self._refresh_title()

    def _toggle_roster_mode(self) -> None:
        self.roster_mode = "squad" if self.roster_mode == "starting_xi" else "starting_xi"
        self.control["roster_mode"] = self.roster_mode
        self._refresh_title()

    def _toggle_focus_mode(self) -> None:
        self.focus_mode = "near_ball" if self.focus_mode == "all" else "all"
        self.control["focus_mode"] = self.focus_mode
        self._refresh_title()

    def _toggle_memory(self) -> None:
        self.memory_enabled = not self.memory_enabled
        self.control["memory_enabled"] = self.memory_enabled
        self._refresh_title()

    def _font_bigger(self) -> None:
        self._set_font_px(self.font_px + 1)

    def _font_smaller(self) -> None:
        self._set_font_px(self.font_px - 1)

    def _set_font_px(self, font_px: int) -> None:
        self.font_px = max(4, min(48, int(font_px)))
        self.overlay.set_font_px(self.font_px)
        self._refresh_title()

    def _refresh_title(self) -> None:
        active = self.control.get("roster_mode_active", self.roster_mode)
        mode_label = "XI" if active == "starting_xi" else "squad"
        focus = self.control.get("focus_mode_active", self.focus_mode)
        focus_label = f"near-ball:{self.near_ball_count}" if focus == "near_ball" else "all"
        mem = self.control.get("memory_enabled_active", self.memory_enabled)
        mem_label = "mem" if mem else "no-mem"
        base = self.cfg.get("ui", {}).get("window_title", "PlayerTag")
        self.setWindowTitle(
            f"{base}  [{self.label_position}, {self.font_px}px, {mode_label}, {focus_label}, {mem_label}]"
        )

    def _on_tick(self) -> None:
        try:
            result: FrameResult = self.out_queue.get_nowait()
        except queue.Empty:
            self._sync_overlay()
            return

        active_mode = self.control.get("roster_mode_active")
        if active_mode and active_mode != self.roster_mode:
            self.roster_mode = str(active_mode)
            self._refresh_title()
        active_focus = self.control.get("focus_mode_active")
        if active_focus and active_focus != self.focus_mode:
            self.focus_mode = str(active_focus)
            self._refresh_title()
        active_mem = self.control.get("memory_enabled_active")
        if active_mem is not None and bool(active_mem) != self.memory_enabled:
            self.memory_enabled = bool(active_mem)
            self._refresh_title()

        frame = result.frame_bgr
        self._frame_size = (frame.shape[1], frame.shape[0])
        if self.show_boxes or self.show_team_labels:
            frame = draw_debug(
                frame,
                result.debug_tracks,
                result.fps,
                show_boxes=self.show_boxes,
                show_team_labels=self.show_team_labels,
                ball_xyxy=result.ball_xyxy,
            )
        self.video.show_bgr(frame)
        self.overlay.set_labels(result.labels)
        self._sync_overlay()

    def _sync_overlay(self) -> None:
        fw, fh = self._frame_size
        self.overlay.sync_to_widget(self.video, fw, fh)

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        self._sync_overlay()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_overlay()

    def closeEvent(self, event) -> None:  # noqa: N802
        self.worker.stop()
        self.worker.join(timeout=2.0)
        self.overlay.close()
        super().closeEvent(event)
