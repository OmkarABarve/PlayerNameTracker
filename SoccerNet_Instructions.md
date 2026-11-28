# SoccerNet Instructions for PlayerTag

## Purpose

Use the gated SoccerNet Raw HQ dataset as a **local research/test source** for PlayerTag: a football broadcast-video system that detects and tracks players, associates a player with a team and jersey number, looks up the name from a roster, and displays a subtle label over the player.

This file is project guidance for Cursor. It is not a substitute for the SoccerNet NDA or the dataset's terms.

## Non-negotiable access and data rules

- The dataset is gated and protected by an NDA. Use it only within the access conditions you accepted.
- Access is personal and account-specific. Do not share Hugging Face tokens, downloaded videos, frames, clips, or other copies/derivatives that expose protected footage.
- Never commit videos, extracted frames, clips, tokens, or credentials to Git. Add data/cache/output directories to `.gitignore`.
- Do not put the videos in public buckets, public repositories, shared drives, or unrestricted servers.
- Do not use SoccerNet footage for a commercial product, public demo, public screening, broadcast, or pitch unless you have separately obtained the necessary rights and permissions. Dataset access does not grant copyright or commercial rights.
- Keep all experiments local and private by default. Ask before uploading any footage or derived media to an external service.
- If the executed NDA conflicts with this file or a dataset-card summary, the executed NDA controls.

## Dataset and repository

Hugging Face dataset: `SoccerNet/SoccerNet_raw_HQ`

The repository stores different representations on separate branches. Do not download an entire branch for initial experiments.

| Branch | Contents per match | Use |
|---|---|---|
| `videos-HQ` | `1_HQ.mkv`, `2_HQ.mkv`, `video.ini` | Highest/original quality; very large |
| `videos-720p` | `1_720p.mkv`, `2_720p.mkv` | Recommended initial full-video prototype |
| `videos-224p` | `1_224p.mkv`, `2_224p.mkv` | Lightweight smoke tests; likely too low-res for jersey OCR |
| `frames-720p-2fps` | `1.tar`, `2.tar` | Pre-extracted frames at 2 FPS; not a continuous video |
| `clips-720p-10s` | `1.tar`, `2.tar` | Action-centred 10-second clips, not complete match halves |
| `clips-720p-10s-zip` | `1.zip`, `2.zip` | Frame representation of action-centred clips |

The standard `videos-720p` representation is 1280x720 at 25 FPS. Each match is split into first-half and second-half files. The directory convention is:

`<competition>/<season>/<date> - <kickoff> <home team> <score> <away team>/`

Relevant competition directory: `england_epl`

Relevant seasons: `2014-2015`, `2015-2016`, `2016-2017`

## Hugging Face authentication

The user has already run `hf auth login`.

- Do not ask the user to paste or reveal their token.
- Do not write the token into source code, `.env`, README, logs, or shell scripts.
- Use the already-authenticated Hugging Face CLI session.
- If access fails, ask the user to verify that the *SoccerNet_raw_HQ* gated repository request is approved for the same Hugging Face account used by `hf auth login`.

## First task: locate the requested Liverpool vs Manchester City match

Do not guess the repository path or assume a fixture exists.

The likely candidate fixtures in the 2015-2016 EPL season are:
- 2015-11-21: Manchester City 1-4 Liverpool
- 2016-03-02: Liverpool 3-0 Manchester City

These are candidate real-world fixtures only. **Their presence in SoccerNet has to be verified from the actual SoccerNet game list / Hugging Face branch tree before downloading.**

### Preferred discovery method

Use the SoccerNet Python package to inspect the published game list:

```bash
python -m pip install --upgrade SoccerNet huggingface_hub
```

Create `scripts/find_soccernet_match.py`:

```python
from SoccerNet.utils import getListGames

terms = ("liverpool", "manchester city")
for split in ("train", "valid", "test", "challenge"):
    try:
        games = getListGames(split=split)
    except Exception as exc:
        print(f"[WARN] Could not read split {split}: {exc}")
        continue

    for game in games:
        normalized = game.lower()
        if all(term in normalized for term in terms) and "england_epl" in normalized:
            print(f"{split}\t{game}")
```

Run:

```bash
python scripts/find_soccernet_match.py
```

If this does not return the candidate fixtures, do not conclude they are absent until you inspect the `england_epl/2015-2016/` directory on the `videos-720p` branch. The game-list helper may have split/version limitations.

### Inspect the Hugging Face branch

Open the repository's Files view and select branch `videos-720p`:

`https://huggingface.co/datasets/SoccerNet/SoccerNet_raw_HQ/tree/videos-720p/england_epl/2015-2016`

Find the exact game directory name. Copy the path exactly; preserve punctuation, spaces, score, and date.

If a game path is found, the expected files are:

- `england_epl/2015-2016/<EXACT_GAME_DIRECTORY>/1_720p.mkv`
- `england_epl/2015-2016/<EXACT_GAME_DIRECTORY>/2_720p.mkv`

Do not invent or normalize the directory name.

## Download only the selected match

After confirming the exact path, download just the two half files. Replace `<EXACT_GAME_DIRECTORY>` with the exact directory name copied from the Hub:

```bash
hf download SoccerNet/SoccerNet_raw_HQ \
  "england_epl/2015-2016/<EXACT_GAME_DIRECTORY>/1_720p.mkv" \
  "england_epl/2015-2016/<EXACT_GAME_DIRECTORY>/2_720p.mkv" \
  --repo-type dataset \
  --revision videos-720p \
  --local-dir "./data/soccernet/videos-720p"
```

If the installed `hf download` CLI does not accept multiple paths in one invocation, run it once per file. Check `hf download --help`; do not silently switch to a full repository download.

If the user's storage and connection permit and jersey detail is too small at 720p, consider downloading only the same match's `1_HQ.mkv`, `2_HQ.mkv`, and `video.ini` from `videos-HQ`. The HQ branch is extremely large overall, but a selective per-match download should avoid fetching the whole branch.

## Validate the downloaded video

1. Confirm both files exist and have plausible non-zero sizes.
2. Use `ffprobe` if installed:

```bash
ffprobe -v error -select_streams v:0 \
  -show_entries stream=width,height,r_frame_rate,duration \
  -of default=noprint_wrappers=1 \
  "PATH_TO_1_720p.mkv"
```

3. Open the first half in VLC and confirm it is an actual broadcast match video.
4. Make a short private test segment (for example 60-120 seconds) with FFmpeg. Keep the source files and derived clips private and access-controlled.
5. Do not upload clips, screenshots, or frames to public issue trackers, public model demos, or third-party services.

## PlayerTag implementation order

Do not build the whole application at once. Implement and test one milestone at a time.

### Milestone 0 — data and playback

- Add a local configuration entry for the selected match's two file paths.
- Build a minimal local video viewer or OpenCV reader with play/pause/seek.
- Show frame dimensions, FPS, current timestamp, and frame index.
- Test both halves and seeking.
- Do not implement screen capture or a transparent desktop overlay yet.

Acceptance test: the user can open either half, play it, pause, seek, and see stable video timestamps.

### Milestone 1 — player detection

- Use a pretrained person detector first (e.g. Ultralytics YOLO).
- Filter tiny detections and obvious non-player regions carefully; avoid hard-coded assumptions that remove distant players.
- Render bounding boxes and confidence scores in debug mode.

Acceptance test: boxes are drawn on players in a representative set of wide shots and close-ups. Record misses and false positives.

### Milestone 2 — multi-object tracking

- Add ByteTrack or another suitable tracker.
- Maintain track IDs across adjacent frames.
- Handle short occlusions and avoid assuming IDs survive camera cuts/replays.
- Detect scene cuts and reset/reinitialize tracks when appropriate.

Acceptance test: inspect several continuous open-play sequences and count ID switches, track fragmentation, and missed players.

### Milestone 3 — team classification

- Start with torso crops and dominant shirt-colour features.
- Cluster the two outfield teams, but account for referees, goalkeepers, shadows, lighting, and colour collisions.
- Keep team assignment confidence and allow unknown.

Acceptance test: report team classification accuracy on manually checked player crops. Do not force a team label when uncertain.

### Milestone 4 — jersey number recognition

- Treat this as the highest-risk stage.
- Try OCR on suitable torso/back crops, but expect poor reads on distant players, front-facing players, motion blur, occlusion, and small numbers.
- Do not assume general-purpose OCR will reliably read football shirt numbers.
- Run OCR intermittently rather than every frame.
- Aggregate predictions over time per track; retain the evidence, confidence, and number of observations.
- Reject ambiguous readings rather than guessing.

Acceptance test: create a small manually labelled evaluation set and report exact-number accuracy, coverage (fraction of player tracks with a readable number), and false confident predictions.

### Milestone 5 — roster mapping

- Use a manually verified CSV first: `team,number,name`.
- Map `(team, jersey_number)` to a player name.
- Do not query a remote spreadsheet on every frame.
- Do not assume a lineup API or public data source has the correct lineup for this exact historical match; verify it separately.

Acceptance test: correct names are returned for known team/number pairs, and unknown or ambiguous pairs show no name.

### Milestone 6 — label rendering

- Render a small, subtle label above or below each tracked player.
- Smooth positions using EMA or a Kalman filter.
- Keep the last reliable identity briefly through temporary OCR loss, but expire it after a configurable period.
- Add a confidence threshold and an option to hide uncertain labels.
- Keep debug boxes/IDs separate from the clean viewing mode.

Acceptance test: labels do not flicker excessively, jump between players, or remain attached after a track is lost.

### Milestone 7 — performance and desktop overlay

Only after the file-based pipeline is reliable:
- Profile end-to-end FPS and latency.
- Skip frames or run OCR less often if needed.
- Add a transparent always-on-top overlay only if the chosen playback/capture approach supports it.
- Keep the video-file viewer as a dependable fallback.

Do not target a hard 25+ FPS until measured on the user's actual hardware. Report detector FPS, tracker FPS, OCR frequency, end-to-end latency, and hardware.

## Evaluation protocol

For each test clip, record:
- player detection precision/recall or at least manually counted misses/false positives;
- tracking ID switches and track fragmentation;
- team classification accuracy and unknown rate;
- jersey-number exact-match accuracy, coverage, and false confident rate;
- player-name mapping accuracy;
- label stability and end-to-end latency/FPS.

Split evaluation clips by match or sequence where possible. Do not tune thresholds on the same exact clips used to report final performance. Keep a record of model versions, settings, and manually checked examples.

## Cursor operating instructions

- First inspect the existing repository and this file. Do not overwrite existing project work.
- Before implementing, report the proposed file changes and ask for approval if they are broad or destructive.
- Start with Milestone 0 only. Do not scaffold all future modules prematurely.
- Use small, testable changes and provide exact commands to run.
- Do not download data automatically without showing the exact paths and expected disk usage and receiving user confirmation.
- Never print, inspect, or request the Hugging Face token.
- Never upload protected SoccerNet media or derivatives to external services.
- When a game path is uncertain, verify it from the Hub tree or official game list rather than guessing.
