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
    opts = dict(
        lock_confidence=0.92,
        lock_min_reads=1,
        soft_lock_confidence=0.75,
        soft_lock_min_reads=3,
        relock_confidence=0.85,
        relock_min_reads=4,
        min_confidence=0.45,
        require_team=True,
        single_digit_min_reads=2,
    )
    opts.update(kwargs)
    return IdentityLock(_Roster(table), **opts)


def test_high_confidence_locks_name():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    lock.observe_ocr(1, "10", 0.95)
    assert lock.label_for(1) == "Philippe Coutinho"
    assert lock.get(1).locked is True


def test_low_confidence_digit_cannot_replace_lock():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    lock.observe_ocr(1, "10", 0.95)
    lock.observe_ocr(1, "1", 0.50)
    lock.observe_ocr(1, "14", 0.60)
    assert lock.label_for(1) == "Philippe Coutinho"


def test_relock_requires_several_strong_reads():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    lock.observe_ocr(1, "10", 0.95)
    for _ in range(3):
        lock.observe_ocr(1, "14", 0.90)
    assert lock.label_for(1) == "Philippe Coutinho"
    lock.observe_ocr(1, "14", 0.90)
    assert lock.label_for(1) == "Jordan Henderson"


def test_ambiguous_number_without_team_stays_hidden():
    lock = _make_lock()
    lock.update_team(1, "unknown")
    lock.observe_ocr(1, "10", 0.99)
    assert lock.label_for(1) is None


def test_unique_number_with_unknown_team_does_not_resolve_when_require_team():
    # Old behaviour named Henderson from #14 with unknown team; that also
    # named Sagna from a misread #3 on Emre Can. Require a shirt team first.
    lock = _make_lock(require_team=True)
    lock.update_team(1, "unknown")
    lock.observe_ocr(1, "14", 0.95)
    assert lock.label_for(1) is None


def test_emre_can_23_misread_as_3_does_not_become_sagna():
    lock = _make_lock(require_team=True, single_digit_min_reads=2)
    # Even if team were somehow City, one lone "3" must not lock.
    lock.update_team(1, "Manchester City")
    lock.observe_ocr(1, "3", 0.99)
    assert lock.label_for(1) is None
    # Unknown team + unique City #3 was the Can->Sagna path.
    lock2 = _make_lock()
    lock2.update_team(2, "unknown")
    lock2.observe_ocr(2, "3", 0.99)
    assert lock2.label_for(2) is None
    # Correct path still works.
    lock3 = _make_lock()
    lock3.update_team(3, "Liverpool")
    lock3.observe_ocr(3, "23", 0.95)
    assert lock3.label_for(3) == "Emre Can"


def test_soft_lock_path():
    lock = _make_lock()
    lock.update_team(1, "Liverpool")
    for _ in range(3):
        lock.observe_ocr(1, "10", 0.78)
    assert lock.label_for(1) == "Philippe Coutinho"


def test_team_mismatch_clears_lock():
    lock = _make_lock(team_mismatch_frames=5)
    lock.update_team(1, "Liverpool")
    lock.observe_ocr(1, "10", 0.95)
    assert lock.label_for(1) == "Philippe Coutinho"
    for _ in range(5):
        lock.update_team(1, "Manchester City")
    assert lock.label_for(1) is None
