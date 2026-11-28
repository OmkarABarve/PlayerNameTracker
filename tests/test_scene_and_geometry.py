import numpy as np

from playertag.geometry import letterbox_mapping
from playertag.scene import SceneCutDetector


def test_scene_cut_detects_large_change():
    det = SceneCutDetector(threshold=0.2, downscale=32)
    a = np.zeros((120, 160, 3), dtype=np.uint8)
    b = np.full((120, 160, 3), 255, dtype=np.uint8)
    assert det.update(a) is False
    assert det.update(b) is True


def test_scene_cut_stable_on_small_noise():
    det = SceneCutDetector(threshold=0.45, downscale=32)
    rng = np.random.default_rng(0)
    base = np.full((120, 160, 3), 40, dtype=np.uint8)
    assert det.update(base) is False
    noisy = np.clip(base.astype(np.int16) + rng.integers(-3, 4, base.shape), 0, 255).astype(np.uint8)
    assert det.update(noisy) is False


def test_letterbox_mapping_centers_and_scales():
    m = letterbox_mapping(1280, 720, 640, 360)
    assert abs(m.scale - 0.5) < 1e-6
    assert abs(m.offset_x) < 1e-6
    assert abs(m.offset_y) < 1e-6
    x, y = m.frame_to_widget(100, 200)
    assert abs(x - 50) < 1e-6
    assert abs(y - 100) < 1e-6


def test_letterbox_mapping_with_bars():
    m = letterbox_mapping(1280, 720, 800, 800)
    # Fit by width: scale = 800/1280 = 0.625; content_h = 450; offset_y = 175
    assert abs(m.scale - 0.625) < 1e-6
    assert abs(m.offset_x) < 1e-6
    assert abs(m.offset_y - 175) < 1e-6
    fx, fy = m.widget_to_frame(m.offset_x + 10, m.offset_y + 20)
    assert abs(fx - 16) < 1e-6
    assert abs(fy - 32) < 1e-6
