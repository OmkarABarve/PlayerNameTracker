# PlayerTag

Prototype that overlays football player names on match video: detect → track → shirt-colour team bind → throttled jersey OCR → high-confidence identity lock → roster lookup → smoothed transparent labels.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Config

Edit [`config.yaml`](config.yaml):

- `video.path` — local file under `data/` (gitignored). SoccerNet download is manual; see [`SoccerNet_Instructions.md`](SoccerNet_Instructions.md).
- `roster.path` — Excel/CSV with `teams` + `players` sheets (sample at `fixtures/rosters/sample_roster.xlsx`).
- `roster.statsbomb_path` — optional local StatsBomb lineup JSON; kit colours still come from the Excel `teams` sheet.
- `label.font_px` — name text size (default `8`).
- `label.position` — `above` or `below` the player.

## Run

```bash
python -m playertag.main
# or
python -m playertag.main --font-px 8 --label-position below
python scripts/run_playertag.py --video path\to\clip.mkv
```

`ui.show_boxes` and `ui.show_team_labels` default off, so playback shows player names only. Press `D` to turn the detection boxes and the team tag above each player on together.

Keys: `Space` pause, `D` boxes and team tags, `S` swap team colours, `P` above/below, `[` / `]` smaller/larger text, `Q` / `Esc` quit.

## Tests

```bash
pytest -q
```

No SoccerNet media is required for unit tests.
