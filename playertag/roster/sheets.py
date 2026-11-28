"""Optional Google Sheet sync into a local Excel/CSV cache."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def refresh_from_google_sheet(
    sheet_id: str,
    destination: str | Path,
    credentials_path: Optional[str | Path] = None,
) -> bool:
    """
    Best-effort refresh of the local roster file from a Google Sheet.

    Returns True on success. Soft-fails (returns False) if the Google client
    is unavailable or the download fails. Frame loop never calls this.
    """
    destination = Path(destination)
    try:
        # Optional dependency; keep soft.
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError:
        logger.warning("Google client libraries not installed; skipping sheet sync")
        return False

    if not credentials_path:
        logger.warning("No Google credentials path configured; skipping sheet sync")
        return False

    try:
        creds = service_account.Credentials.from_service_account_file(
            str(credentials_path),
            scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
        )
        service = build("sheets", "v4", credentials=creds, cache_discovery=False)
        # Export teams!A:C and players!A:C as CSV-like text into destination CSV.
        result_teams = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=sheet_id, range="teams!A:C")
            .execute()
        )
        result_players = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=sheet_id, range="players!A:C")
            .execute()
        )
        # Write a simple one-sheet CSV cache: team,jersey_color,number,name
        teams_rows = result_teams.get("values") or []
        players_rows = result_players.get("values") or []
        team_color = {}
        for row in teams_rows[1:]:
            if len(row) >= 2:
                team_color[row[0]] = row[1]
        lines = ["team,jersey_color,number,name"]
        for row in players_rows[1:]:
            if len(row) < 3:
                continue
            team, number, name = row[0], row[1], row[2]
            color = team_color.get(team, "")
            lines.append(f"{team},{color},{number},{name}")
        destination = destination.with_suffix(".csv")
        destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True
    except Exception as exc:  # noqa: BLE001 — soft fail by design
        logger.warning("Google Sheet sync failed: %s", exc)
        return False
