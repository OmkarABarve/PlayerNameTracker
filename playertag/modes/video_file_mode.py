"""Video-file mode: play a local match file inside PlayerTag."""

from __future__ import annotations

from typing import Any, Dict

from PyQt6.QtWidgets import QApplication

from playertag.ui import MainWindow


def run_video_file_mode(cfg: Dict[str, Any], app: QApplication | None = None) -> int:
    """
    Own-window playback of a video file with an overlay locked to that widget.

    This is the original prototype path. Screen stream mode is separate.
    """
    owns_app = app is None
    if app is None:
        app = QApplication([])
    window = MainWindow(cfg)
    window.show()
    code = app.exec()
    return int(code) if owns_app else int(code)
