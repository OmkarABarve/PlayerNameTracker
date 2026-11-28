from playertag.smooth.ema import EmaSmoother


def test_ema_glides_toward_new_position():
    s = EmaSmoother(alpha=0.5, position="above")
    a1 = s.update(1, (0, 100, 100, 200), "A")
    assert a1.x == 50
    assert a1.y == 92  # 100 - 8
    a2 = s.update(1, (100, 100, 200, 200), "A")
    # midpoint 150; ema = 0.5*150 + 0.5*50 = 100
    assert a2.x == 100
    assert a2.y == 92


def test_ema_below_uses_bottom():
    s = EmaSmoother(alpha=1.0, position="below")
    a = s.update(2, (10, 20, 30, 40), "B")
    assert a.x == 20
    assert a.y == 48


def test_ema_set_position_toggles_anchor():
    s = EmaSmoother(alpha=1.0, position="above")
    s.set_position("below")
    a = s.update(2, (10, 20, 30, 40), "B")
    assert a.y == 48
    s.set_position("above")
    b = s.update(3, (10, 20, 30, 40), "C")
    assert b.y == 12


def test_ema_prune_and_reset():
    s = EmaSmoother(alpha=0.5)
    s.update(1, (0, 0, 10, 10), "A")
    s.prune({2})
    assert 1 not in s._state
    s.update(3, (0, 0, 10, 10), "C")
    s.reset()
    assert s._state == {}
