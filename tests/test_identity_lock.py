from playertag.identity.voter import IdentityLock
from playertag.roster.base import InMemoryRoster
from playertag.roster.base import RosterProvider


class _Roster(RosterProvider):
    def __init__(self, table: InMemoryRoster):
        self._table = table

    def table(self) -> InMemoryRoster:
        return self._table


def _make_lock(**kwargs) -> IdentityLock:
    table = InMemoryRoster()
    table.set_kit("Liverpool", (200, 16, 46))
    table.set_kit("Manchester City", (108, 171, 221))
    table.add_player("Liverpool", 10, "Philippe Coutinho")
    table.add_player("Manchester City", 10, "Sergio Aguero")
    table.add_player("Liverpool", 14, "Jordan Henderson")
    table.add_player("Liverpool", 23, "Emre Can")
    table.add_player("Manchester City", 3, "Bacary Sagna")
    table.add_player("Liverpool", 6, "Dejan Lovren")
    table.add_player("Manchester City", 6, "Fernando")
    opts = dict(
        lock_confidence=0.92,
        lock_min_reads=1,
        soft_lock_confidence=0.75,
        soft_lock_min_reads=3,
        relock_confidence=0.85,
        relock_min_reads=4,
        min_confidence=0.45,
        require_team=False,
        strict=False,
        single_digit_min_reads=2,
        shared_number_min_reads=2,
        wrong_club_frames=3,
        handoff_frames=60,
        handoff_max_dist=110.0,
    )
    opts.update(kwargs)
    return IdentityLock(_Roster(table), **opts)


def test_high_confidence_locks_name():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    # #10 is shared → needs shared_number_min_reads.
    lock.observe_ocr(1, "10", 0.95)
    lock.observe_ocr(1, "10", 0.95)
    assert lock.label_for(1) == "Philippe Coutinho"


def test_unique_number_without_team_locks_in_all_mode():
    lock = _make_lock(require_team=False, strict=False)
    lock.update_team(1, "unknown")
    lock.observe_ocr(1, "14", 0.95)
    assert lock.label_for(1) == "Jordan Henderson"


def test_shared_number_needs_team_even_in_all_mode():
    lock = _make_lock()
    lock.update_team(1, "unknown")
    lock.observe_ocr(1, "6", 0.99)
    lock.observe_ocr(1, "6", 0.99)
    assert lock.label_for(1) is None


def test_sticky_when_number_hidden_same_club():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    lock.observe_ocr(1, "10", 0.95)
    lock.observe_ocr(1, "10", 0.95)
    lock.observe_ocr(1, None, 0.1)
    lock.update_team(1, "unknown")
    assert lock.label_for(1) == "Philippe Coutinho"


def test_fernando_cleared_on_liverpool_shirt():
    """City #6 must not stay on a red Liverpool body."""
    lock = _make_lock(wrong_club_frames=3)
    lock.update_team(1, "Manchester City")
    lock.observe_ocr(1, "6", 0.95)
    lock.observe_ocr(1, "6", 0.95)
    assert lock.label_for(1) == "Fernando"
    # Track jumps onto Lovren — hide immediately, clear after streak.
    lock.update_team(1, "Liverpool")
    assert lock.label_for(1) is None
    lock.update_team(1, "Liverpool")
    lock.update_team(1, "Liverpool")
    assert lock.get(1).locked is False
    lock.observe_ocr(1, "6", 0.95)
    lock.observe_ocr(1, "6", 0.95)
    assert lock.label_for(1) == "Dejan Lovren"


def test_handoff_reattaches_after_track_id_flip():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    lock.set_anchor(1, 100.0, 200.0)
    lock.observe_ocr(1, "14", 0.95)
    assert lock.label_for(1) == "Jordan Henderson"

    # Track 1 dies; new track 7 appears nearby with Liverpool shirt.
    lock.prune_with_handoff(live_ids=set(), centers={})
    lock.update_team(7, "Liverpool")
    lock.set_anchor(7, 105.0, 205.0)
    lock.reattach_handoffs({7: (105.0, 205.0)})
    assert lock.label_for(7) == "Jordan Henderson"


def test_handoff_will_not_give_city_name_to_liverpool():
    lock = _make_lock()
    lock.update_team(1, "Manchester City")
    lock.set_anchor(1, 100.0, 200.0)
    lock.observe_ocr(1, "6", 0.95)
    lock.observe_ocr(1, "6", 0.95)
    assert lock.label_for(1) == "Fernando"
    lock.prune_with_handoff(live_ids=set(), centers={})
    lock.update_team(7, "Liverpool")
    lock.prune_with_handoff(live_ids={7}, centers={7: (105.0, 205.0)})
    assert lock.label_for(7) is None


def test_relock_requires_several_strong_reads():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    lock.observe_ocr(1, "10", 0.95)
    lock.observe_ocr(1, "10", 0.95)
    for _ in range(3):
        lock.observe_ocr(1, "14", 0.90)
    assert lock.label_for(1) == "Philippe Coutinho"
    lock.observe_ocr(1, "14", 0.90)
    assert lock.label_for(1) == "Jordan Henderson"


def test_soft_lock_path():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    # soft_lock_min_reads=3, shared also needs 2 — three medium reads of #10.
    for _ in range(3):
        lock.observe_ocr(1, "10", 0.78)
    assert lock.label_for(1) == "Philippe Coutinho"


def test_strict_mode_clears_wrong_club_immediately():
    lock = _make_lock(strict=True)
    lock.update_team(1, "Manchester City")
    lock.observe_ocr(1, "6", 0.95)
    lock.observe_ocr(1, "6", 0.95)
    assert lock.label_for(1) == "Fernando"
    lock.update_team(1, "Liverpool")
    assert lock.label_for(1) is None
