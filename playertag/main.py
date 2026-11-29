"""PlayerTag entry point — dispatches video-file or screen-stream mode."""

from __future__ import annotations

import argparse
import sys

from PyQt6.QtWidgets import QApplication

from playertag.config import load_config


def _apply_common_overrides(cfg: dict, args: argparse.Namespace) -> None:
    if args.video:
        cfg.setdefault("video", {})["path"] = args.video
    if args.roster:
        cfg.setdefault("roster", {})["path"] = args.roster
    if args.font_px is not None:
        cfg.setdefault("label", {})["font_px"] = max(4, int(args.font_px))
    if args.label_position is not None:
        cfg.setdefault("label", {})["position"] = args.label_position
    if args.roster_mode is not None:
        cfg.setdefault("roster", {})["mode"] = args.roster_mode
    if args.focus_mode is not None:
        cfg.setdefault("focus", {})["mode"] = args.focus_mode
    if args.near_ball_count is not None:
        cfg.setdefault("focus", {})["near_ball_count"] = max(1, int(args.near_ball_count))
    if args.memory is not None:
        cfg.setdefault("memory", {})["enabled"] = bool(args.memory)
    if args.mode is not None:
        cfg.setdefault("source", {})["mode"] = args.mode
    if args.pick_region:
        cfg.setdefault("screen", {})["pick_region"] = True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PlayerTag prototype")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument(
        "--mode",
        choices=("video_file", "video_file2", "screen_stream"),
        default=None,
        help="video_file = first half; video_file2 = second half; screen_stream = VLC / broadcast capture",
    )
    parser.add_argument("--video", default=None, help="Override video path (video_file mode)")
    parser.add_argument("--roster", default=None, help="Override roster.xlsx / .csv path")
    parser.add_argument("--font-px", type=int, default=None, help="Name label font size")
    parser.add_argument(
        "--label-position",
        choices=("above", "below"),
        default=None,
        help="Place name labels above or below each player",
    )
    parser.add_argument(
        "--roster-mode",
        choices=("starting_xi", "squad"),
        default=None,
        help="starting_xi = only starters; squad = full roster sheet",
    )
    parser.add_argument(
        "--focus-mode",
        choices=("all", "near_ball"),
        default=None,
        help="all = every named player; near_ball = only N closest to the ball",
    )
    parser.add_argument(
        "--near-ball-count",
        type=int,
        default=None,
        help="How many players to label around the ball in near_ball mode",
    )
    parser.add_argument(
        "--memory",
        dest="memory",
        action="store_true",
        default=None,
        help="Enable appearance memory (re-attach names after camera pans)",
    )
    parser.add_argument(
        "--no-memory",
        dest="memory",
        action="store_false",
        help="Disable appearance memory (default)",
    )
    parser.add_argument(
        "--pick-region",
        action="store_true",
        help="Screen stream: drag a rectangle over VLC / the stream window",
    )
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    _apply_common_overrides(cfg, args)

    roster_cfg = cfg.get("roster", {})
    sheet_id = roster_cfg.get("google_sheet_id")
    if sheet_id:
        from playertag.roster.sheets import refresh_from_google_sheet
        import os

        refresh_from_google_sheet(
            sheet_id,
            roster_cfg.get("path", "fixtures/rosters/sample_roster.xlsx"),
            credentials_path=os.environ.get("PLAYERTAG_GOOGLE_CREDENTIALS"),
        )

    source_mode = str(cfg.get("source", {}).get("mode", "video_file")).strip().lower()
    if source_mode == "video_file2":
        second = cfg.get("video", {}).get("video_file2")
        if not second:
            print("video.video_file2 is not set in config.", file=sys.stderr)
            return 2
        if not args.video:
            cfg.setdefault("video", {})["path"] = second
        source_mode = "video_file"
    elif source_mode in {"screen", "screen_stream", "vlc", "broadcast", "stream"}:
        source_mode = "screen_stream"
    else:
        source_mode = "video_file"

    app = QApplication(sys.argv)
    if source_mode == "screen_stream":
        from playertag.modes.screen_stream_mode import run_screen_stream_mode

        return run_screen_stream_mode(
            cfg,
            app,
            pick_region=bool(cfg.get("screen", {}).get("pick_region", False)),
        )

    from playertag.modes.video_file_mode import run_video_file_mode

    return run_video_file_mode(cfg, app)


if __name__ == "__main__":
    raise SystemExit(main())
