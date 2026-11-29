from playertag.capture.screen import ScreenRegion, region_from_config


def test_region_from_config():
    cfg = {
        "screen": {
            "left": 10,
            "top": 20,
            "width": 800,
            "height": 450,
            "monitor": 1,
        }
    }
    region = region_from_config(cfg)
    assert region == ScreenRegion(left=10, top=20, width=800, height=450, monitor=1)
    assert region.as_mss_dict()["width"] == 800


def test_region_defaults():
    region = region_from_config({})
    assert region.width == 1280
    assert region.height == 720
