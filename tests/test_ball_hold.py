from playertag.focus.ball_hold import BallHold
from playertag.focus.near_ball import FocusHold


def test_ball_hold_survives_brief_misses():
    hold = BallHold(hold_frames=5, ema_alpha=1.0)
    assert hold.update((100, 100, 110, 110), 1280, 720) is not None
    for _ in range(5):
        assert hold.update(None, 1280, 720) is not None
    assert hold.update(None, 1280, 720) is None


def test_ball_hold_rejects_huge_box():
    hold = BallHold(hold_frames=5, max_box_area_frac=0.02)
    # Almost full-frame "ball" is a false positive.
    assert hold.update((0, 0, 1000, 700), 1280, 720) is None


def test_focus_hold_sticky():
    fh = FocusHold(sticky_frames=2)
    live = {1, 2, 3}
    assert fh.update({1, 2}, live) == {1, 2}
    # 2 leaves top-N but stays sticky for 2 frames.
    assert 2 in fh.update({1}, live)
    assert 2 in fh.update({1}, live)
    assert 2 not in fh.update({1}, live)
