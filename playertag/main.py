"""PlayerTag entry point."""

from __future__ import annotations

import argparse
import sys

from PyQt6.QtWidgets import QApplication

from playertag.config import load_config
from playertag.ui import MainWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PlayerTag prototype")
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--video",
        default=None,
        help="Override video path",
    )
    parser.add_argument(
        "--roster",
        default=None,
        help="Override roster.xlsx / .csv path",
    )
    parser.add_argument(
        "--font-px",
        type=int,
        default=None,
        help="Name label font size in points (default from config, currently 8)",
    )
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
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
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

    # Soft Google Sheet sync at startup only.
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

    app = QApplication(sys.argv)
    window = MainWindow(cfg)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
