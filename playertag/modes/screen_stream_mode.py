"""
Screen stream mode: capture VLC / browser / broadcast window via mss.

Separate from video-file mode. Names are drawn on a click-through overlay
pinned to the captured screen region. A small control panel owns the hotkeys.
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Any, Dict, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QKeySequence, QShortcut

from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from playertag.capture.screen import ScreenRegion, ScreenSource, region_from_config
from playertag.modes.region_picker import pick_screen_region
from playertag.pipeline import Pipeline
from playertag.render.overlay import OverlayWindow
from playertag.types import FrameResult


def apply_pipeline_controls(pipeline: Pipeline, control: Dict[str, Any]) -> None:
    """Shared control-dict handling for the screen-stream worker."""
    if control.pop("swap_teams", False):
        pipeline.toggle_team_swap()
    position = control.pop("label_position", None)
    if position is not None:
        pipeline.set_label_position(str(position))
    roster_mode = control.pop("roster_mode", None)
    if roster_mode is not None:
        applied = pipeline.set_roster_mode(str(roster_mode))
        control["roster_mode_active"] = applied
    focus_mode = control.pop("focus_mode", None)
    if focus_mode is not None:
        applied_focus = pipeline.set_focus_mode(str(focus_mode))
        control["focus_mode_active"] = applied_focus
    near_ball_count = control.pop("near_ball_count", None)
    if near_ball_count is not None:
        pipeline.set_near_ball_count(int(near_ball_count))
    memory_enabled = control.pop("memory_enabled", None)
    if memory_enabled is not None:
        applied_mem = pipeline.set_memory_enabled(bool(memory_enabled))
        control["memory_enabled_active"] = applied_mem
    new_region = control.pop("screen_region", None)
    if new_region is not None and hasattr(control.get("_source"), "set_region"):
        control["_source"].set_region(new_region)


class ScreenPipelineWorker(threading.Thread):
    """Captures the chosen screen region and runs the PlayerTag pipeline."""

    def __init__(
        self,
        cfg: Dict[str, Any],
        region: ScreenRegion,
        out_queue: queue.Queue,
        control: Dict[str, Any],
    ):
        super().__init__(name="screen-pipeline-worker", daemon=True)
        self.cfg = cfg
        self.region = region
        self.out_queue = out_queue
        self.control = control
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        screen_cfg = self.cfg.get("screen", {})
        target_fps = float(screen_cfg.get("target_fps", 25))
        try:
            source = ScreenSource(self.region, target_fps=target_fps)
        except Exception as exc:  # noqa: BLE001
            import cv2
            import numpy as np

            blank = np.zeros((720, 1280, 3), dtype=np.uint8)
            cv2.putText(
                blank,
                f"Screen capture failed: {exc}",
                (40, 360),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2,
            )
            self._push(FrameResult(frame_bgr=blank, fps=0.0))
            return

        self.control["_source"] = source
        pipeline = Pipeline(self.cfg)
        frame_period = 1.0 / max(target_fps, 1.0)
        drop_late = bool(screen_cfg.get("drop_late_frames", True))
        next_t = time.perf_counter()

        try:
            while not self._stop_event.is_set():
                if self.control.get("paused"):
                    time.sleep(0.05)
                    continue

                apply_pipeline_controls(pipeline, self.control)

                region = self.control.get("active_region")
                if isinstance(region, ScreenRegion):
                    source.set_region(region)

                ok, frame = source.read()
                if not ok or frame is None:
                    time.sleep(0.01)
                    continue

                now = time.perf_counter()
                if drop_late and now > next_t + frame_period:
                    next_t = now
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
            self.control.pop("_source", None)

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


class ScreenStreamWindow(QMainWindow):
    """
    Tiny control strip for screen stream mode.

    Names are drawn only on the click-through overlay over VLC — there is
    intentionally no video preview (that caused the recursive window-in-window).
    """

    def __init__(self, cfg: Dict[str, Any], region: ScreenRegion):
        super().__init__()
        self.cfg = cfg
        self.region = region
        self.setWindowTitle(
            cfg.get("ui", {}).get("window_title", "PlayerTag") + " — Screen stream"
        )
        # Stay above VLC chrome but never act as a second video surface.
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )

        ui_cfg = cfg.get("ui", {})
        debug_on = bool(ui_cfg.get("debug", False))
        self.show_debug = bool(ui_cfg.get("show_boxes", debug_on) or ui_cfg.get("show_team_labels", debug_on))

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
        self._last_fps = 0.0
        self._last_named = 0

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet("font-size: 12px;")

        buttons = QHBoxLayout()
        self.btn_pick = QPushButton("Re-pick region")
        self.btn_pick.clicked.connect(self._repick_region)
        self.btn_quit = QPushButton("Quit")
        self.btn_quit.clicked.connect(self.close)
        buttons.addWidget(self.btn_pick)
        buttons.addWidget(self.btn_quit)
        layout.addWidget(self.status)
        layout.addLayout(buttons)
        self.setCentralWidget(central)
        self.setFixedWidth(420)
        self.adjustSize()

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
            "active_region": self.region,
        }
        self.worker = ScreenPipelineWorker(cfg, region, self.out_queue, self.control)
        self.worker.start()
        self._park_away_from_region()
        self._refresh_status()

        self._frame_size = (region.width, region.height)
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
        QShortcut(QKeySequence("R"), self, activated=self._repick_region)
        QShortcut(QKeySequence("]"), self, activated=self._font_bigger)
        QShortcut(QKeySequence("["), self, activated=self._font_smaller)
        QShortcut(QKeySequence("Q"), self, activated=self.close)
        QShortcut(QKeySequence("Esc"), self, activated=self.close)

    def _toggle_pause(self) -> None:
        self.control["paused"] = not self.control.get("paused", False)
        self._refresh_status()

    def _toggle_debug(self) -> None:
        # No video preview — D just shows fps / named count in the control strip.
        self.show_debug = not self.show_debug
        self._refresh_status()

    def _swap_teams(self) -> None:
        self.control["swap_teams"] = True

    def _toggle_label_position(self) -> None:
        self.label_position = "below" if self.label_position == "above" else "above"
        self.control["label_position"] = self.label_position
        self._refresh_status()

    def _toggle_roster_mode(self) -> None:
        self.roster_mode = "squad" if self.roster_mode == "starting_xi" else "starting_xi"
        self.control["roster_mode"] = self.roster_mode
        self._refresh_status()

    def _toggle_focus_mode(self) -> None:
        self.focus_mode = "near_ball" if self.focus_mode == "all" else "all"
        self.control["focus_mode"] = self.focus_mode
        self._refresh_status()

    def _toggle_memory(self) -> None:
        self.memory_enabled = not self.memory_enabled
        self.control["memory_enabled"] = self.memory_enabled
        self._refresh_status()

    def _font_bigger(self) -> None:
        self._set_font_px(self.font_px + 1)

    def _font_smaller(self) -> None:
        self._set_font_px(self.font_px - 1)

    def _set_font_px(self, font_px: int) -> None:
        self.font_px = max(4, min(48, int(font_px)))
        self.overlay.set_font_px(self.font_px)
        self._refresh_status()

    def _repick_region(self) -> None:
        region = pick_screen_region()
        if region is None:
            return
        self.region = region
        self.control["active_region"] = region
        self._frame_size = (region.width, region.height)
        self._park_away_from_region()
        self._refresh_status()

    def _park_away_from_region(self) -> None:
        """Keep the control strip off the VLC capture rectangle so mss never sees it."""
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        panel_w = self.width()
        panel_h = self.height()
        # Prefer top-right of the desktop; if that overlaps the capture, try bottom-right.
        candidates = [
            (geo.right() - panel_w - 12, geo.top() + 12),
            (geo.right() - panel_w - 12, geo.bottom() - panel_h - 12),
            (geo.left() + 12, geo.top() + 12),
            (geo.left() + 12, geo.bottom() - panel_h - 12),
        ]
        rx1, ry1 = self.region.left, self.region.top
        rx2, ry2 = rx1 + self.region.width, ry1 + self.region.height

        def overlaps(x: int, y: int) -> bool:
            return not (x + panel_w < rx1 or x > rx2 or y + panel_h < ry1 or y > ry2)

        for x, y in candidates:
            if not overlaps(x, y):
                self.move(max(geo.left(), x), max(geo.top(), y))
                return
        # Fallback: sit just below the capture region if possible.
        self.move(max(geo.left(), rx1), min(geo.bottom() - panel_h, ry2 + 8))

    def _refresh_status(self) -> None:
        mode_label = "XI" if self.roster_mode == "starting_xi" else "squad"
        focus_label = f"near-ball:{self.near_ball_count}" if self.focus_mode == "near_ball" else "all"
        mem_label = "mem" if self.memory_enabled else "no-mem"
        paused = "PAUSED" if self.control.get("paused") else "live"
        debug_bit = ""
        if self.show_debug:
            debug_bit = f"  ·  {self._last_fps:.0f} fps, {self._last_named} named"
        self.status.setText(
            f"Overlay on VLC ({paused}){debug_bit}\n"
            f"region=({self.region.left},{self.region.top}) "
            f"{self.region.width}x{self.region.height}  |  "
            f"{self.label_position}, {self.font_px}px, {mode_label}, {focus_label}, {mem_label}\n"
            f"Keys: Space · S swap · P · X · B · M · R re-pick · Q quit"
        )
        self.setWindowTitle(
            f"PlayerTag Screen  [{self.label_position}, {self.font_px}px, {mode_label}, {focus_label}, {mem_label}]"
        )
        self.adjustSize()

    def _on_tick(self) -> None:
        try:
            result: FrameResult = self.out_queue.get_nowait()
        except queue.Empty:
            self._sync_overlay()
            return

        frame = result.frame_bgr
        self._frame_size = (frame.shape[1], frame.shape[0])
        self._last_fps = float(result.fps)
        self._last_named = len(result.labels)
        if self.show_debug:
            self._refresh_status()
        # Names only go on the transparent overlay over VLC — never a second video window.
        self.overlay.set_labels(result.labels)
        self._sync_overlay()

    def _sync_overlay(self) -> None:
        fw, fh = self._frame_size
        self.overlay.sync_to_screen_region(
            self.region.left,
            self.region.top,
            self.region.width,
            self.region.height,
            fw,
            fh,
        )

    def closeEvent(self, event) -> None:  # noqa: N802
        self.worker.stop()
        self.worker.join(timeout=2.0)
        self.overlay.close()
        super().closeEvent(event)


def resolve_screen_region(cfg: Dict[str, Any], pick: bool) -> Optional[ScreenRegion]:
    if pick or bool(cfg.get("screen", {}).get("pick_region", False)):
        return pick_screen_region()
    return region_from_config(cfg)


def run_screen_stream_mode(
    cfg: Dict[str, Any],
    app: QApplication | None = None,
    *,
    pick_region: bool = False,
) -> int:
    """
    Capture a VLC / broadcast / browser video rectangle and overlay names on it.
    """
    owns_app = app is None
    if app is None:
        app = QApplication([])

    region = resolve_screen_region(cfg, pick=pick_region)
    if region is None:
        QMessageBox.warning(
            None,
            "PlayerTag",
            "No screen region selected. Set screen.left/top/width/height in config.yaml "
            "or pass --pick-region.",
        )
        return 1

    # Persist the chosen region into cfg for the worker.
    cfg.setdefault("screen", {})
    cfg["screen"].update(
        {
            "left": region.left,
            "top": region.top,
            "width": region.width,
            "height": region.height,
        }
    )

    window = ScreenStreamWindow(cfg, region)
    window.show()
    code = app.exec()
    return int(code)
