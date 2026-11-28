import numpy as np

from playertag.focus.near_ball import nearest_track_ids, player_anchor


def test_player_anchor_is_feet():
    assert player_anchor((10, 20, 30, 40)) == (20.0, 40.0)


def test_nearest_track_ids_picks_closest():
    # Ball near the right side.
    ball = (90, 90, 110, 110)
    ids = [1, 2, 3, 4]
    boxes = np.array(
        [
            [0, 0, 20, 40],      # far left
            [80, 60, 100, 100],  # near ball
            [70, 70, 90, 95],    # also near
            [200, 200, 220, 240],  # far
        ],
        dtype=float,
    )
    chosen = nearest_track_ids(ids, boxes, ball, count=2)
    assert chosen == {2, 3}


def test_no_ball_means_no_labels():
    ids = [1, 2]
    boxes = np.array([[0, 0, 10, 10], [20, 20, 30, 30]], dtype=float)
    assert nearest_track_ids(ids, boxes, None, count=5) == set()


def test_count_caps_results():
    ball = (50, 50, 60, 60)
    ids = [10, 11, 12]
    boxes = np.array(
        [
            [40, 40, 55, 55],
            [45, 45, 58, 58],
            [48, 48, 59, 59],
        ],
        dtype=float,
    )
    assert len(nearest_track_ids(ids, boxes, ball, count=1)) == 1
