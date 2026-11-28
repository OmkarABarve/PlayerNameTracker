"""Parse jersey colors from spreadsheet cells."""

from __future__ import annotations

from typing import Optional, Tuple

NAMED = {
    "red": (200, 16, 46),
    "blue": (108, 171, 221),
    "skyblue": (108, 171, 221),
    "white": (245, 245, 245),
    "black": (20, 20, 20),
    "yellow": (255, 215, 0),
    "gold": (255, 215, 0),
    "green": (0, 166, 81),
    "orange": (255, 140, 0),
    "purple": (108, 48, 130),
    "pink": (255, 105, 180),
    "claret": (128, 0, 32),
    "navy": (0, 34, 68),
}


def parse_color(value: object) -> Optional[Tuple[int, int, int]]:
    if value is None:
        return None
    if isinstance(value, (tuple, list)) and len(value) == 3:
        return tuple(int(v) for v in value)  # type: ignore[return-value]
    text = str(value).strip()
    if not text:
        return None
    lower = text.lower()
    if lower in NAMED:
        return NAMED[lower]
    if text.startswith("#") and len(text) == 7:
        return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
    if "," in text:
        parts = [p.strip() for p in text.split(",")]
        if len(parts) == 3:
            return (int(parts[0]), int(parts[1]), int(parts[2]))
    raise ValueError(f"Unrecognized color value: {value!r}")
