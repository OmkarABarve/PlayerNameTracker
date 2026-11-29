"""Roster lookup interface and in-memory table."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple


@dataclass(frozen=True)
class TeamKit:
    team: str
    jersey_color: Tuple[int, int, int]  # RGB 0-255
    gk_color: Optional[Tuple[int, int, int]] = None


@dataclass
class InMemoryRoster:
    """Cached squad table used by every RosterProvider."""

    players: Dict[Tuple[str, int], str] = field(default_factory=dict)
    kits: Dict[str, TeamKit] = field(default_factory=dict)

    def lookup(self, team: str | None, number: int) -> str | None:
        if team:
            return self.players.get((team, number))
        matches = [name for (t, n), name in self.players.items() if n == number]
        if len(matches) == 1:
            return matches[0]
        return None

    def teams(self) -> List[str]:
        return sorted(self.kits.keys())

    def numbers_for(self, team: str) -> List[int]:
        return sorted(n for (t, n) in self.players if t == team)

    def teams_with_number(self, number: int) -> List[str]:
        return sorted({t for (t, n) in self.players if n == int(number)})

    def add_player(self, team: str, number: int, name: str) -> None:
        self.players[(team, int(number))] = name

    def set_kit(
        self,
        team: str,
        jersey_color: Tuple[int, int, int],
        gk_color: Optional[Tuple[int, int, int]] = None,
    ) -> None:
        self.kits[team] = TeamKit(team=team, jersey_color=jersey_color, gk_color=gk_color)

    def merge_players(self, rows: Iterable[Tuple[str, int, str]]) -> None:
        for team, number, name in rows:
            self.add_player(team, number, name)


class RosterProvider(ABC):
    """Loads a roster once; frame loop only calls lookup."""

    @abstractmethod
    def table(self) -> InMemoryRoster:
        raise NotImplementedError

    def lookup(self, team: str | None, number: int) -> str | None:
        return self.table().lookup(team, number)

    def kits(self) -> Dict[str, TeamKit]:
        return self.table().kits
