"""Transparent, click-through, always-on-top name overlay (Windows)."""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import Qt, QPoint, QRect
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PyQt6.QtWidgets import QWidget

from playertag.geometry import LetterboxMapping, letterbox_mapping
from playertag.smooth.ema import LabelAnchor


class OverlayWindow(QWidget):
    def __init__(
        self,
        opacity: float = 0.72,
        font_px: int = 8,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.opacity = opacity
        self.font_px = max(4, int(font_px))
        self._labels: List[LabelAnchor] = []
        self._mapping: Optional[LetterboxMapping] = None
        self._frame_size = (1280, 720)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_click_through()

    def _apply_click_through(self) -> None:
        try:
            import ctypes

            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOOLWINDOW = 0x00000080
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                hwnd,
                GWL_EXSTYLE,
                style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW,
            )
        except Exception:
            # Non-Windows or restricted; Qt transparent-for-mouse still helps.
            pass

    def sync_to_widget(self, video_widget: QWidget, frame_w: int, frame_h: int) -> None:
        self._frame_size = (frame_w, frame_h)
        geo = video_widget.geometry()
        top_left = video_widget.mapToGlobal(QPoint(0, 0))
        self.setGeometry(QRect(top_left, geo.size()))
        self._mapping = letterbox_mapping(frame_w, frame_h, geo.width(), geo.height())

    def sync_to_screen_region(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        frame_w: int,
        frame_h: int,
    ) -> None:
        """Pin the overlay to an absolute screen rectangle (VLC / stream capture)."""
        self._frame_size = (frame_w, frame_h)
        self.setGeometry(QRect(int(left), int(top), int(width), int(height)))
        self._mapping = letterbox_mapping(frame_w, frame_h, int(width), int(height))

    def set_font_px(self, font_px: int) -> None:
        self.font_px = max(4, int(font_px))
        self.update()

    def set_labels(self, labels: List[LabelAnchor]) -> None:
        self._labels = list(labels)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        alpha = max(0.0, min(1.0, self.opacity))
        fill = QColor(255, 255, 255)
        fill.setAlphaF(alpha)
        font = QFont("Segoe UI", self.font_px, QFont.Weight.Normal)
        painter.setFont(font)

        mapping = self._mapping
        metrics = QFontMetrics(font)
        for lab in self._labels:
            if mapping is None:
                x, y = lab.x, lab.y
            else:
                x, y = mapping.frame_to_widget(lab.x, lab.y)
            text_w = metrics.horizontalAdvance(lab.name)
            tx = int(x - 0.5 * text_w)
            ty = int(y)
            # Soft shadow then text (non-bold 8px default).
            painter.setPen(QColor(0, 0, 0, int(140 * alpha)))
            painter.drawText(tx + 1, ty + 1, lab.name)
            painter.setPen(fill)
            painter.drawText(tx, ty, lab.name)
        painter.end()
