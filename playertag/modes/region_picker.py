"""Fullscreen drag-to-select capture region for screen stream mode."""

from __future__ import annotations

from typing import Optional, Tuple

from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from playertag.capture.screen import ScreenRegion


class RegionPicker(QWidget):
    """Dim the screen and let the user drag a rectangle over VLC / the stream."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setWindowState(Qt.WindowState.WindowFullScreen)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self._result: Optional[ScreenRegion] = None

        # Cover the virtual desktop.
        screens = QGuiApplication.screens()
        if screens:
            geo = screens[0].geometry()
            for s in screens[1:]:
                geo = geo.united(s.geometry())
            self.setGeometry(geo)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def selected_region(self) -> Optional[ScreenRegion]:
        return self._result

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition().toPoint()
            self._current = self._origin
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._origin is not None:
            self._current = event.globalPosition().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._origin is not None:
            end = event.globalPosition().toPoint()
            rect = QRect(self._origin, end).normalized()
            if rect.width() >= 32 and rect.height() >= 32:
                self._result = ScreenRegion(
                    left=int(rect.left()),
                    top=int(rect.top()),
                    width=int(rect.width()),
                    height=int(rect.height()),
                    monitor=1,
                )
            self.close()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._result = None
            self.close()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))
        if self._origin is not None and self._current is not None:
            local_a = self.mapFromGlobal(self._origin)
            local_b = self.mapFromGlobal(self._current)
            rect = QRect(local_a, local_b).normalized()
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect, Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setPen(QPen(QColor(0, 220, 80), 2))
            painter.drawRect(rect)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(
                24,
                36,
                "Drag over the VLC / stream video area. Release to confirm. Esc cancels.",
            )
        else:
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(
                24,
                36,
                "Drag over the VLC / stream video area. Esc cancels.",
            )
        painter.end()


def pick_screen_region() -> Optional[ScreenRegion]:
    """
    Blocking helper: show picker, return region or None.

    Creates a QApplication if one does not exist yet.
    """
    app = QApplication.instance()
    owns_app = False
    if app is None:
        app = QApplication([])
        owns_app = True
    picker = RegionPicker()
    picker.show()
    # Process until closed.
    while picker.isVisible():
        app.processEvents()
    region = picker.selected_region()
    if owns_app:
        # Caller will create the real app; do not exec forever here.
        pass
    return region
