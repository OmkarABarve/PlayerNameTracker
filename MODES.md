# PlayerTag modes and toggles

Plain-English guide to the switches in this app.  
**Update this file whenever a new mode, toggle, or hotkey is added.**

---

## Roster mode (who can get a name)

| Mode | What it means | When to use |
|---|---|---|
| **Starting XI** (`starting_xi`) | Only players marked as starters in the roster can be named. | Default. Fewer wrong names, because OCR can only match numbers that started the match. |
| **Full squad** (`squad`) | Anyone in the roster sheet can be named, including the bench. | When substitutes are on, or you want wider coverage. |

**How to set it**
- Config: `roster.mode: starting_xi` or `squad`
- CLI: `--roster-mode starting_xi` or `--roster-mode squad`
- In app: press **`X`** to flip between XI and squad

**How starters are marked**  
In the Excel `players` sheet, put `yes` in the `starting` column for the 11 who started (plus you can mark the GK the same way). Bench rows leave `starting` blank.

Window title shows `XI` or `squad` so you can see the active mode.

---

## Focus mode (who on the pitch gets a label)

| Mode | What it means | When to use |
|---|---|---|
| **All** (`all`) | Any identified player can show a name. | Default wide view. |
| **Near ball** (`near_ball`) | Only the closest **N** players to the ball get names. If the ball has been missing for a while, **no names** are shown. | Cleaner “around the action” view. Also saves OCR work on distant players. |

**How to set it**
- Config:
  ```yaml
  focus:
    mode: near_ball   # or all
    near_ball_count: 5
    ball_hold_frames: 25   # keep last ball ~1s so labels do not blink
    focus_sticky_frames: 12
  ```
- CLI: `--focus-mode near_ball --near-ball-count 5`
- In app: press **`B`** to flip between all and near-ball

The ball is found with the same YOLO model (COCO sports-ball). Ball detection on broadcast video often flickers, so PlayerTag **holds** the last good ball position for about a second and keeps a player in the near-ball set briefly after they leave the top N. That stops names blinking on and off. Debug mode (`D`) draws a yellow box on the ball when it is seen or held.

**Why near-ball can mis-name more easily**  
OCR budget is spent on the scrum around the ball. Players are close and overlap, so tracks swap and jersey crops are messier. A bad read (e.g. **23 → 3**) used to lock a unique City number as **Bacary Sagna** on a red shirt when team was still `unknown`. Guards now: require a known team before naming, demand two agreeing reads for single-digit numbers, prefer 2-digit OCR when close, and drop team-mismatched locks faster in near-ball mode.

Window title shows `all` or `near-ball:5` (the number is your N).

---

## Label position

| Mode | What it means |
|---|---|
| **Above** | Name sits above the player. |
| **Below** | Name sits below the player. |

**How to set it**
- Config: `label.position: above` or `below`
- CLI: `--label-position above` or `below`
- In app: press **`P`**

---

## Label text size

Names use a small font by default (`font_px: 8`, half of the original 16).

**How to set it**
- Config: `label.font_px: 8` (any number from about 4 to 48)
- CLI: `--font-px 8`
- In app: **`[`** smaller, **`]`** larger

---

## Debug marks

| Toggle | What it means |
|---|---|
| **Boxes + team tags** | Shows detection boxes, track info, and team tags on the video. Off by default for a clean view. |

**How to set it**
- Config: `ui.show_boxes` / `ui.show_team_labels` (or `ui.debug: true` for both)
- In app: press **`D`**

---

## Team colours

| Toggle | What it means |
|---|---|
| **Swap teams** | Flips which colour cluster is which club (e.g. if City and Liverpool look swapped). |

**How to set it**
- Config: `team.swap: true` or `false`
- In app: press **`S`**

---

## Playback

| Key | What it does |
|---|---|
| **Space** | Pause / resume |
| **Q** or **Esc** | Quit |

---

## Identity / confidence (config only for now)

These are not hotkeys yet. They live under `identity:` and `ocr:` in `config.yaml`.

| Setting | Simple meaning |
|---|---|
| `ocr.min_confidence` | Ignore very weak jersey reads. |
| `identity.lock_confidence` | How sure OCR must be to lock a name from one clear read. |
| `identity.soft_lock_*` | Lock from several agreeing medium-strength reads. |
| `identity.relock_*` | How hard it is to change a locked name to a different number. |

Lower lock confidence → more names, but more mistakes.  
Starting XI mode → fewer legal numbers → fewer mistakes for the same confidence.

---

## OCR backend (config only)

| Mode | What it means |
|---|---|
| `easyocr` | Default jersey reader (same CUDA stack as YOLO on Windows). |
| `paddle` | Optional swap if installed. |

Set with `ocr.backend` in `config.yaml`.

---

## Quick key map

| Key | Action |
|---|---|
| `Space` | Pause / play |
| `D` | Debug boxes and team tags |
| `S` | Swap team colours |
| `P` | Name above / below |
| `X` | Starting XI / full squad |
| `B` | All players / near ball |
| `[` / `]` | Smaller / larger name text |
| `Q` / `Esc` | Quit |

---

## Change log for this file

- **2026-11-28** — First version. Documented label position, font size, debug, team swap, playback, confidence knobs, OCR backend. Added **Starting XI vs full squad** roster mode (`X`).
- **2026-11-28** — Added **Near ball** focus mode (`near_ball` / hotkey `B`): label only the N players closest to the ball; hide names when the ball is off-screen.
- **2026-11-28** — Fixed near-ball blinking: hold last ball position (`ball_hold_frames`) and sticky focus set (`focus_sticky_frames`).
- **2026-11-28** — Hardened naming for near-ball: require team, stricter single-digit OCR, faster team-mismatch unlock (Can #23 no longer becomes Sagna #3).
