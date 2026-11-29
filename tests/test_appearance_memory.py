import numpy as np

from playertag.identity.appearance_memory import (
    AppearanceMemory,
    extract_appearance_feature,
)
from playertag.identity.voter import IdentityLock
from playertag.roster.base import InMemoryRoster, RosterProvider


class _Roster(RosterProvider):
    def __init__(self, table: InMemoryRoster):
        self._table = table

    def table(self) -> InMemoryRoster:
        return self._table


def _add_noise(img: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    noise = rng.integers(0, 12, size=img.shape, dtype=np.uint8)
    return np.clip(img.astype(np.int16) + noise.astype(np.int16), 0, 255).astype(np.uint8)


def _red_crop(seed: int = 0) -> np.ndarray:
    img = np.zeros((128, 64, 3), dtype=np.uint8)
    img[:, :] = (40, 40, 200)
    img[20:60, 10:50] = (30, 30, 180)
    return _add_noise(img, seed)


def _blue_crop(seed: int = 0) -> np.ndarray:
    img = np.zeros((128, 64, 3), dtype=np.uint8)
    img[:, :] = (200, 160, 80)
    img[20:60, 10:50] = (210, 170, 90)
    return _add_noise(img, seed)


def test_feature_is_normalized():
    feat = extract_appearance_feature(_red_crop())
    assert feat is not None
    assert abs(float(np.linalg.norm(feat)) - 1.0) < 1e-5


def test_gallery_remembers_and_matches_same_look():
    mem = AppearanceMemory(match_threshold=0.70, margin=0.02)
    f1 = extract_appearance_feature(_red_crop(1))
    f2 = extract_appearance_feature(_red_crop(2))
    assert f1 is not None and f2 is not None
    mem.remember(f1, team="Liverpool", number=10, name="Philippe Coutinho", frame_index=0)
    hit = mem.match(f2, team="Liverpool")
    assert hit is not None
    assert hit.name == "Philippe Coutinho"
    assert hit.number == 10


def test_gallery_respects_team_and_exclude():
    mem = AppearanceMemory(match_threshold=0.70, margin=0.02)
    red = extract_appearance_feature(_red_crop(3))
    blue = extract_appearance_feature(_blue_crop(3))
    assert red is not None and blue is not None
    mem.remember(red, team="Liverpool", number=10, name="Philippe Coutinho", frame_index=0)
    mem.remember(blue, team="Manchester City", number=10, name="Sergio Aguero", frame_index=1)

    assert mem.match(red, team="Manchester City") is None
    hit = mem.match(red, team="Liverpool", exclude_names={"Philippe Coutinho"})
    assert hit is None


def test_apply_memory_lock():
    table = InMemoryRoster()
    table.set_kit("Liverpool", (200, 16, 46))
    table.add_player("Liverpool", 10, "Philippe Coutinho")
    lock = IdentityLock(_Roster(table), require_team=True)
    ok = lock.apply_memory_lock(
        7, team="Liverpool", number=10, name="Philippe Coutinho"
    )
    assert ok is True
    assert lock.label_for(7) == "Philippe Coutinho"
    assert lock.apply_memory_lock(7, team="Liverpool", number=10, name="Philippe Coutinho") is False


def test_memory_reset_clears_gallery():
    mem = AppearanceMemory()
    feat = extract_appearance_feature(_red_crop(5))
    assert feat is not None
    mem.remember(feat, team="Liverpool", number=14, name="Jordan Henderson", frame_index=1)
    assert mem.size() == 1
    mem.reset()
    assert mem.size() == 0
