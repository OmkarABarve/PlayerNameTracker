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

## Run

```bash
python -m playertag.main
# or
python scripts/run_playertag.py --video path\to\clip.mkv
```

Keys: `Space` pause, `D` debug boxes, `S` swap team colours, `Q` / `Esc` quit.

## Tests

```bash
pytest -q
```

No SoccerNet media is required for unit tests.
