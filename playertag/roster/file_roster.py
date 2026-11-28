"""Load roster from Excel (.xlsx) or CSV."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from openpyxl import load_workbook

from playertag.roster.base import InMemoryRoster, RosterProvider
from playertag.roster.colors import parse_color
from playertag.roster.mode_roster import ModeRoster


def _truthy_starting(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return int(value) == 1
    text = str(value).strip().lower()
    return text in {"1", "y", "yes", "true", "start", "starter", "starting", "xi"}


class FileRoster(RosterProvider):
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._table = InMemoryRoster()
        self._starting = InMemoryRoster()
        self.reload()

    def table(self) -> InMemoryRoster:
        return self._table

    def starting_table(self) -> InMemoryRoster:
        return self._starting

    def reload(self) -> None:
        self._table = InMemoryRoster()
        self._starting = InMemoryRoster()
        suffix = self.path.suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            self._load_xlsx()
        elif suffix == ".csv":
            self._load_csv()
        else:
            raise ValueError(f"Unsupported roster file type: {self.path}")
        # Kits on the XI table mirror the squad kits.
        for team, kit in self._table.kits.items():
            self._starting.set_kit(team, kit.jersey_color, kit.gk_color)

    def _add_player(self, team: str, number: int, name: str, starting: bool) -> None:
        self._table.add_player(team, number, name)
        if starting:
            self._starting.add_player(team, number, name)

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
                starting = _truthy_starting(data.get("starting") or data.get("xi") or data.get("starter"))
                self._add_player(team, int(data["number"]), str(data["name"]).strip(), starting)
            # Optional dedicated starting_xi sheet overrides / fills starters.
            if "starting_xi" in names:
                xi = wb["starting_xi"]
                xi_headers = [str(c.value).strip().lower() if c.value else "" for c in next(xi.iter_rows(min_row=1, max_row=1))]
                for row in xi.iter_rows(min_row=2, values_only=True):
                    data = dict(zip(xi_headers, row))
                    team = str(data.get("team") or "").strip()
                    if not team or data.get("number") is None:
                        continue
                    number = int(data["number"])
                    name = str(data.get("name") or self._table.lookup(team, number) or "").strip()
                    if not name:
                        continue
                    self._table.add_player(team, number, name)
                    self._starting.add_player(team, number, name)
        else:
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
                    starting = _truthy_starting(data.get("starting") or data.get("xi") or data.get("starter"))
                    self._add_player(team, int(data["number"]), str(data["name"]).strip(), starting)
        wb.close()

    def _load_csv(self) -> None:
        with self.path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for raw in reader:
                data = {(k or "").strip().lower(): v for k, v in raw.items()}
                team = str(data.get("team") or "").strip()
                if not team:
                    continue
                if data.get("jersey_color") and team not in self._table.kits:
                    jersey = parse_color(data.get("jersey_color"))
                    if jersey is not None:
                        gk = parse_color(data.get("gk_color")) if data.get("gk_color") else None
                        self._table.set_kit(team, jersey, gk)
                if data.get("number") not in (None, "") and data.get("name"):
                    starting = _truthy_starting(data.get("starting") or data.get("xi") or data.get("starter"))
                    self._add_player(team, int(data["number"]), str(data["name"]).strip(), starting)


def load_roster(
    path: str | Path,
    statsbomb_path: Optional[str | Path] = None,
    mode: str = "starting_xi",
) -> ModeRoster:
    """Load Excel/CSV (and optional StatsBomb lineup) into a mode-aware roster."""
    from playertag.roster.statsbomb import StatsBombRoster

    base = FileRoster(path)
    squad = base.table()
    starting = base.starting_table()

    if statsbomb_path:
        sb = StatsBombRoster(statsbomb_path, kits_from=squad)
        # StatsBomb lineups are the starting list (+ bench when present).
        # Prefer them as the XI table; keep Excel squad as full list when richer.
        sb_table = sb.table()
        if len(squad.players) <= len(sb_table.players):
            squad = sb_table
        starting = sb_table

    return ModeRoster(squad=squad, starting_xi=starting, mode=mode)
