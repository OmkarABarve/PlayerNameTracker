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
- `roster.path` — Excel/CSV with `teams` + `players` sheets (sample at `fixtures/rosters/sample_roster.xlsx`). Mark starters with `starting=yes`.
- `roster.mode` — `starting_xi` (default) or `squad`. See [`MODES.md`](MODES.md).
- `roster.statsbomb_path` — optional local StatsBomb lineup JSON; kit colours still come from the Excel `teams` sheet.
- `focus.mode` — `all` or `near_ball` (only N players closest to the ball).
- `focus.near_ball_count` — how many players to keep around the ball (default `5`).
- `label.font_px` — name text size (default `8`).
- `label.position` — `above` or `below` the player.

## Run

```bash
# Video-file mode (default): play a local match inside PlayerTag
python -m playertag.main
python -m playertag.main --mode video_file --video path\to\clip.mkv

# Screen-stream mode: overlay names on VLC / a broadcast window
pip install mss
python -m playertag.main --mode screen_stream --pick-region

python -m playertag.main --font-px 8 --label-position below --roster-mode starting_xi
python -m playertag.main --focus-mode near_ball --near-ball-count 5
python -m playertag.main --memory   # re-attach names after camera pans (hotkey M)
```

`ui.show_boxes` and `ui.show_team_labels` default off, so playback shows player names only. Press `D` to turn the detection boxes and the team tag above each player on together.

Keys: `Space` pause, `D` boxes and team tags, `S` swap team colours, `P` above/below, `X` starting XI / full squad, `B` all / near ball, `[` / `]` smaller/larger text, `Q` / `Esc` quit.

All modes and toggles are listed in plain English in [`MODES.md`](MODES.md). Keep that file updated when adding new ones.

## Tests

```bash
pytest -q
```

No SoccerNet media is required for unit tests.
