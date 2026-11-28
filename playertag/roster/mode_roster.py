"""Roster with full-squad and starting-XI modes."""

from __future__ import annotations

from typing import Dict, Literal

from playertag.roster.base import InMemoryRoster, RosterProvider, TeamKit

RosterMode = Literal["squad", "starting_xi"]


class ModeRoster(RosterProvider):
    """
    Keeps the full squad in memory and a smaller starting-XI table.

    Mode `starting_xi` only resolves names for players marked as starters.
    Mode `squad` uses everyone in the file. Kit colours always come from the
    full table so team clustering still works.
    """

    def __init__(
        self,
        squad: InMemoryRoster,
        starting_xi: InMemoryRoster | None = None,
        mode: str = "starting_xi",
    ):
        self._squad = squad
        self._starting = starting_xi if starting_xi is not None else InMemoryRoster(kits=dict(squad.kits))
        # Ensure kits exist on the XI table even if it was empty.
        if not self._starting.kits:
            for team, kit in squad.kits.items():
                self._starting.set_kit(team, kit.jersey_color, kit.gk_color)
        self._mode: RosterMode = "squad"
        self.set_mode(mode)

    def table(self) -> InMemoryRoster:
        return self._starting if self._mode == "starting_xi" else self._squad

    def kits(self) -> Dict[str, TeamKit]:
        return self._squad.kits

    @property
    def mode(self) -> RosterMode:
        return self._mode

    def set_mode(self, mode: str) -> RosterMode:
        normalized = str(mode or "starting_xi").strip().lower().replace("-", "_")
        if normalized in {"xi", "starting", "starters", "starting_xi", "startingxi"}:
            if not self._starting.players:
                # No starter flags in the file — fall back so labels still work.
                self._mode = "squad"
            else:
                self._mode = "starting_xi"
        else:
            self._mode = "squad"
        return self._mode

    def toggle_mode(self) -> RosterMode:
        return self.set_mode("squad" if self._mode == "starting_xi" else "starting_xi")

    def active_count(self) -> int:
        return len(self.table().players)

    def squad_count(self) -> int:
        return len(self._squad.players)

    def starting_count(self) -> int:
        return len(self._starting.players)
