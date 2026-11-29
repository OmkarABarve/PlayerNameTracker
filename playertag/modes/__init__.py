"""App run modes: video file vs screen stream (VLC / broadcast)."""

from playertag.modes.video_file_mode import run_video_file_mode
from playertag.modes.screen_stream_mode import run_screen_stream_mode

__all__ = ["run_video_file_mode", "run_screen_stream_mode"]
