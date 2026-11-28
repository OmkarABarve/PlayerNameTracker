"""Load roster from Excel (.xlsx) or CSV."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from openpyxl import load_workbook

from playertag.roster.base import InMemoryRoster, RosterProvider
from playertag.roster.colors import parse_color


class FileRoster(RosterProvider):
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._table = InMemoryRoster()
        self.reload()

    def table(self) -> InMemoryRoster:
        return self._table

    def reload(self) -> None:
        self._table = InMemoryRoster()
        suffix = self.path.suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            self._load_xlsx()
        elif suffix == ".csv":
            self._load_csv()
        else:
            raise ValueError(f"Unsupported roster file type: {self.path}")

    def _load_xlsx(self) -> None:
        wb = load_workbook(self.path, read_only=True, data_only=True)
        names = set(wb.sheetnames)
        if "teams" in names and "players" in names:
            teams = wb["teams"]
            headers = [str(c.value).strip().lower() if c.value else "" for c in next(teams.iter_rows(min_row=1, max_row=1))]
            for row in teams.iter_rows(min_row=2, values_only=True):
                data = dict(zip(headers, row))
                team = str(data.get("team") or "").strip()
                if not team:
                    continue
                jersey = parse_color(data.get("jersey_color"))
                if jersey is None:
                    continue
                gk = parse_color(data.get("gk_color")) if data.get("gk_color") else None
                self._table.set_kit(team, jersey, gk)
            players = wb["players"]
            headers = [str(c.value).strip().lower() if c.value else "" for c in next(players.iter_rows(min_row=1, max_row=1))]
            for row in players.iter_rows(min_row=2, values_only=True):
                data = dict(zip(headers, row))
                team = str(data.get("team") or "").strip()
                if not team or data.get("number") is None or data.get("name") is None:
                    continue
                self._table.add_player(team, int(data["number"]), str(data["name"]).strip())
        else:
            # Single-sheet: team, jersey_color, number, name [, gk_color]
            sheet = wb[wb.sheetnames[0]]
            headers = [str(c.value).strip().lower() if c.value else "" for c in next(sheet.iter_rows(min_row=1, max_row=1))]
            for row in sheet.iter_rows(min_row=2, values_only=True):
                data = dict(zip(headers, row))
                team = str(data.get("team") or "").strip()
                if not team:
                    continue
                if data.get("jersey_color") is not None and team not in self._table.kits:
                    jersey = parse_color(data.get("jersey_color"))
                    if jersey is not None:
                        gk = parse_color(data.get("gk_color")) if data.get("gk_color") else None
                        self._table.set_kit(team, jersey, gk)
                if data.get("number") is not None and data.get("name") is not None:
                    self._table.add_player(team, int(data["number"]), str(data["name"]).strip())
        wb.close()

    def _load_csv(self) -> None:
        with self.path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for raw in reader:
                data = { (k or "").strip().lower(): v for k, v in raw.items() }
                team = str(data.get("team") or "").strip()
                if not team:
                    continue
                if data.get("jersey_color") and team not in self._table.kits:
                    jersey = parse_color(data.get("jersey_color"))
                    if jersey is not None:
                        gk = parse_color(data.get("gk_color")) if data.get("gk_color") else None
                        self._table.set_kit(team, jersey, gk)
                if data.get("number") not in (None, "") and data.get("name"):
                    self._table.add_player(team, int(data["number"]), str(data["name"]).strip())


def load_roster(
    path: str | Path,
    statsbomb_path: Optional[str | Path] = None,
) -> RosterProvider:
    """Load Excel/CSV, optionally overlay StatsBomb lineup players."""
    from playertag.roster.statsbomb import StatsBombRoster

    base = FileRoster(path)
    if statsbomb_path:
        return StatsBombRoster(statsbomb_path, kits_from=base.table())
    return base
