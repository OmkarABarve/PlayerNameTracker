"""Load a local StatsBomb lineup JSON into the roster table."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from playertag.roster.base import InMemoryRoster, RosterProvider


class StatsBombRoster(RosterProvider):
    """
    Reads a local lineup file shaped like StatsBomb lineups:
    a list of team objects with team_name and lineup[{player_name, jersey_number}, ...].

    Kit colors are taken from kits_from (typically the Excel teams sheet).
    """

    def __init__(self, path: str | Path, kits_from: InMemoryRoster | None = None):
        self.path = Path(path)
        self._table = InMemoryRoster()
        if kits_from is not None:
            for team, kit in kits_from.kits.items():
                self._table.set_kit(team, kit.jersey_color, kit.gk_color)
        self.reload()

    def table(self) -> InMemoryRoster:
        return self._table

    def reload(self) -> None:
        # Keep existing kits; replace players from JSON.
        kits = dict(self._table.kits)
        self._table = InMemoryRoster(kits=kits)
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self._ingest(payload)

    def _ingest(self, payload: Any) -> None:
        if isinstance(payload, dict) and "lineup" in payload:
            teams = [payload]
        elif isinstance(payload, list):
            teams = payload
        else:
            raise ValueError("StatsBomb lineup must be a list of team objects or one team object")

        for team_obj in teams:
            team_name = str(team_obj.get("team_name") or team_obj.get("team") or "").strip()
            if not team_name:
                continue
            for player in team_obj.get("lineup") or []:
                name = str(player.get("player_name") or player.get("name") or "").strip()
                number = player.get("jersey_number", player.get("number"))
                if not name or number is None:
                    continue
                self._table.add_player(team_name, int(number), name)
            # Flat alternative: team_name / player_name / jersey_number rows
            if "player_name" in team_obj and "jersey_number" in team_obj:
                self._table.add_player(
                    team_name,
                    int(team_obj["jersey_number"]),
                    str(team_obj["player_name"]).strip(),
                )
