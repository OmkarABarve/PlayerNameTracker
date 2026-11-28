from pathlib import Path

from playertag.roster.colors import parse_color
from playertag.roster.file_roster import FileRoster, load_roster
from playertag.roster.statsbomb import StatsBombRoster
from playertag.team.color_cluster import TeamClassifier
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
ROSTER = ROOT / "fixtures" / "rosters" / "sample_roster.xlsx"
LINEUP = ROOT / "fixtures" / "statsbomb" / "sample_lineup.json"


def test_parse_color_formats():
    assert parse_color("#C8102E") == (200, 16, 46)
    assert parse_color("108,171,221") == (108, 171, 221)
    assert parse_color("red")[0] == 200


def test_file_roster_lookup():
    roster = FileRoster(ROSTER)
    assert roster.lookup("Liverpool", 10) == "Philippe Coutinho"
    assert roster.lookup("Manchester City", 10) == "Sergio Aguero"
    assert roster.lookup("Liverpool", 99) is None


def test_ambiguous_and_unique_without_team():
    roster = FileRoster(ROSTER)
    assert roster.lookup(None, 10) is None  # both teams have 10
    assert roster.lookup(None, 9) == "Christian Benteke"


def test_statsbomb_join_keeps_kit_colors():
    base = FileRoster(ROSTER)
    sb = StatsBombRoster(LINEUP, kits_from=base.table())
    assert sb.lookup("Liverpool", 10) == "Philippe Coutinho"
    assert "Liverpool" in sb.kits()
    assert sb.kits()["Liverpool"].jersey_color == (200, 16, 46)


def test_load_roster_with_statsbomb_path():
    roster = load_roster(ROSTER, LINEUP, mode="squad")
    assert roster.lookup("Manchester City", 7) == "Raheem Sterling"
    assert roster.kits()["Manchester City"].jersey_color is not None


def test_starting_xi_mode_hides_bench():
    roster = load_roster(ROSTER, mode="starting_xi")
    assert roster.mode == "starting_xi"
    assert roster.lookup("Liverpool", 10) == "Philippe Coutinho"
    # Bench / non-starter should not resolve in XI mode.
    assert roster.lookup("Liverpool", 9) is None
    assert roster.lookup("Manchester City", 72) is None
    roster.set_mode("squad")
    assert roster.lookup("Liverpool", 9) == "Christian Benteke"
    assert roster.lookup("Manchester City", 72) == "Kelechi Iheanacho"


def test_toggle_roster_mode():
    roster = load_roster(ROSTER, mode="starting_xi")
    assert roster.toggle_mode() == "squad"
    assert roster.toggle_mode() == "starting_xi"


def test_cluster_binds_to_sheet_colors():
    roster = FileRoster(ROSTER)
    clf = TeamClassifier(roster.kits(), outlier_lab_distance=80.0)
    # Synthetic red and sky-blue torso medians (BGR).
    red_bgr = np.array([46, 16, 200], dtype=np.float64)
    blue_bgr = np.array([221, 171, 108], dtype=np.float64)
    labels = clf.classify_colors([red_bgr, blue_bgr, red_bgr, blue_bgr])
    assert labels.count("Liverpool") >= 1
    assert labels.count("Manchester City") >= 1
