# PlayerTag: Overall Plan

A system that watches football (soccer) video, identifies players by jersey number, looks up their names from a roster, and shows a subtle name label that follows each player, like a FIFA-style tracker.

---

## 1. Vision and Intentions

**One-line pitch:** Make matches easier to follow by putting the right name next to the right player, smoothly and unobtrusively, from a single video feed.

**Why this exists**
- Casual viewers often can't tell who is who, especially on wide tactical cameras.
- Big broadcasters pay for stadium tracking systems. Smaller broadcasters, OTT streams, lower leagues and clubs have nothing comparable.
- A single-feed, software-only approach could fill that gap at a much lower cost.

**Design principles**
1. **Subtle:** small, low-opacity, soft text. Never bright, never distracting.
2. **Smooth:** labels glide with the player; no jitter, no flicker.
3. **Trustworthy:** a wrong name is worse than no name. Show a label only when confident.
4. **Configurable:** label above or below the player, size, opacity, which teams to show.
5. **Efficient:** real-time on a consumer GPU (target 25+ FPS), with OCR run sparingly.
6. **Pre-made first:** use pre-trained models, and fine-tune only what testing proves is weak.

**Non-goals (for now)**
- Stats, heatmaps, or tactical analysis.
- Perfect accuracy on every camera angle.
- Handling every league and every kit on day one.

---

## 2. Landscape (who already does this)

| Type | Examples | Typical customers |
|---|---|---|
| Stadium tracking and data | Second Spectrum (Genius Sports), Stats Perform, Hawk-Eye (Sony), TRACAB (Chyron) | Leagues, clubs, betting companies, large broadcasters |
| Broadcast-feed tracking | SkillCorner | Clubs, analytics teams, data buyers |
| Automated camera and analytics | Pixellot, Spiideo | Lower leagues, academies, clubs |
| Graphics engines | Vizrt, Chyron | Broadcasters (they draw the labels) |

**Our gap:** single-feed player naming for small broadcasters, OTT platforms and streamers who can't afford stadium installs.

---

## 3. Product Modes

| Mode | What it is | Difficulty | Revenue potential |
|---|---|---|---|
| **A. Local desktop overlay** | Runs on the viewer's PC, captures the screen, draws labels | Easy to prototype | Low, with legal and DRM issues |
| **B. B2B processing service** | Takes a clean video feed (RTMP/SRT/HLS/file), outputs player metadata or a labelled feed | Medium | Highest |
| **C. Player-side overlay SDK** | Web video player draws labels from a metadata stream produced by B | Medium | Good for OTT platforms |
| **D. Browser extension** | Overlay on websites' video | Hard (see section 5) | Low and fragile |

**Recommended path:** build A as the prototype to prove the tech, then pivot the architecture into B (+ C) as the actual product.

---

## 4. Core Technical Pipeline

```
Video source
   |
   v
[1] Frame capture  (file / mss screen capture / stream ingest)
   |
   v
[2] Person detection   (pre-trained YOLO)
   |
   v
[3] Multi-object tracking   (ByteTrack / BoT-SORT) -> persistent track IDs
   |
   v
[4] Team classification   (shirt colour clustering, GK/referee handling)
   |
   v
[5] Jersey number reading   (OCR on torso crop, every N frames per track)
   |
   v
[6] Temporal voting   (majority vote per track ID, confidence threshold)
   |
   v
[7] Roster lookup   (team + number -> name, local cache)
   |
   v
[8] Smoothing   (EMA / Kalman on label position)
   |
   v
[9] Rendering   (overlay window / burned-in video / metadata stream)
```

**Key technical notes**
- **Jersey OCR is the hardest part.** Start with PaddleOCR or EasyOCR on torso crops. If weak, fine-tune a small classifier on a jersey-number dataset (e.g., SoccerNet jersey data; check its license terms for commercial use).
- **Voting over time** is what makes accuracy usable. Never trust a single frame.
- **Last known name:** when a player turns and the number is hidden, keep the previously identified name for a few seconds.
- **Scene cuts:** detect (histogram difference) and reset or re-match tracks.
- **Roster:** CSV with `team, number, name`. Sync from a Google Sheet occasionally; never query live per frame.
- **Lineups matter:** the roster for each match should be the squad list, so the number-to-name mapping is unambiguous.

---

## 5. Deployment Options

### 5.1 Browser extension: should it be one?

**Short answer: not first.**

Pros:
- Easy distribution (extension store), familiar to users.
- Can overlay directly on a page's video element.

Cons:
- **DRM:** protected streams (most paid sports services use Widevine) show black frames when captured or read from a canvas. An extension cannot get around this, and shouldn't try.
- **Heavy ML in the browser:** possible with ONNX Runtime Web / WebGPU, but detection + tracking + OCR at 25 FPS is demanding, and performance varies by device.
- **Fragile:** breaks when sites change their player.
- **Rights and store policies:** capturing broadcast content can conflict with terms of service.

When an extension makes sense: later, for **non-DRM sources** or for a **player-side SDK** that simply reads a metadata stream from your server and draws labels (no frame capture needed).

### 5.2 Desktop app

- **Prototype:** Python (OpenCV, Ultralytics, supervision, PaddleOCR, PyQt overlay).
- **Packaged version:** Electron or Tauri front end with a local inference engine (ONNX Runtime / TensorRT), or a PyInstaller-packaged Python app.
- **Overlay:** transparent, click-through, always-on-top window drawn over the capture region.
- **Hardware:** an NVIDIA GPU (RTX 3060 or better) gives comfortable headroom; Apple Silicon is workable with CoreML/ONNX.
- **Limits:** the same DRM black-screen issue applies to screen capture of protected streams.

### 5.3 Server-side service (the real business product)

- **Input:** RTMP, SRT, HLS or file upload from the broadcaster's clean feed (no DRM issue, because they own the content).
- **Processing:** GPU workers (cloud or on-prem).
- **Output options:**
  1. **Metadata stream (preferred):** timestamped JSON (track ID, bounding box, name, confidence) over WebSocket or timed metadata. The player or graphics engine draws labels. Lowest bandwidth, easiest to integrate.
  2. **Burned-in video:** labels rendered into the video, simple for customers, but less flexible.
  3. **Graphics-engine integration:** push data to Vizrt/Chyron or output key+fill (NDI/SDI) for broadcast workflows.
- **Latency:** live OTT can usually tolerate a few seconds of delay; live-to-air broadcast is stricter. Delaying the video slightly and syncing metadata by timestamp is the usual approach.

---

## 6. Hosting and Infrastructure

| Option | Best for | Notes |
|---|---|---|
| **Cloud GPU** (AWS g4dn/g5, GCP, Azure) | Early B2B pilots, scaling | Pay per use; costs add up on live 90-minute matches |
| **GPU rental platforms** (RunPod, Lambda, etc.) | Cheaper experiments and demos | Less enterprise-grade |
| **On-prem edge box** (RTX workstation / NVIDIA Jetson) | Broadcasters wanting data to stay on site and minimal latency | Hardware logistics, support burden |
| **Local on user device** | Consumer app | No hosting cost, but depends on user hardware |

**Suggested stack for the service:** containerised workers (Docker), a job/stream manager, a small API (FastAPI), WebSocket gateway for metadata, object storage for roster and config, basic monitoring (FPS, latency, confidence stats).

**Cost thinking:** estimate GPU-hours per match and per customer early. Price per match or per month must clearly exceed that cost.

---

## 7. Screen Capture Permission and Pitching

**Do you need screen-recording permission?**
- **macOS:** yes. The OS asks for Screen Recording permission the first time the app captures.
- **Windows:** generally no prompt, though capture APIs may show a border or indicator.
- **Linux (Wayland):** yes, via the system portal prompt.
- **Browser (`getDisplayMedia`):** yes, the user picks a tab, window or screen each time.

**When pitching to broadcasters: avoid screen capture entirely.**
- It looks like a hack and invites DRM, privacy and rights questions.
- Instead, demo with: (1) a polished **pre-recorded demo video**, and (2) a **live demo on a file or feed** you upload, where the system processes clean video.
- Offer a **pilot on their own feed** (a recorded match first), which is how professional vendors work.

**If a consumer app does request capture permission:**
- Explain plainly why, in-app, before the OS prompt appears.
- Capture video only, never audio.
- Process locally and store nothing; say so clearly.
- Let users limit capture to a chosen window or region.

**Demo footage:** use clips you have rights to (your own recordings, licensed footage, or permissively licensed datasets). Don't build a pitch around unlicensed broadcast footage.

---

## 8. Business Model Ideas

- **Per-match pricing** for small broadcasters and streamers.
- **Monthly subscription** for leagues or OTT platforms (unlimited matches, capped concurrency).
- **Pilot, then annual contract** for broadcasters.
- **Setup fee** for roster/lineup integration and graphics-engine integration.
- **Possible add-ons:** more languages, stats overlays, highlight tagging (later).

**Target customers, in order of ease:** lower-league and regional broadcasters, OTT/streaming startups, club TV channels, esports-style football content creators, then mid-tier broadcasters.

---

## 9. Legal, Privacy and Rights Checklist

- Confirm licensing of any datasets or models used commercially (YOLO/Ultralytics license terms, dataset terms).
- Confirm player-name usage in a broadcast context is covered by the customer's rights (broadcasters generally already name players; you supply a tool, not the content).
- Respect DRM; never attempt to circumvent it.
- Data protection: if any viewer data is processed, define what is stored (ideally nothing).
- Get a lawyer's review before selling commercially.

---

## 10. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Jersey number unreadable (distance, angle, motion blur) | Temporal voting, higher-res crops, fine-tuned OCR, "last known name" memory |
| Wrong name shown | Confidence threshold, show nothing when unsure, per-match lineup constraint |
| Camera cuts and zooms break tracking | Scene-cut detection, re-identification by team + number |
| Occlusion and crowded penalty areas | Tracker tuning, keep labels at low confidence hidden |
| Performance drops below real time | Frame skipping for OCR, smaller models, TensorRT/ONNX, resolution scaling |
| Similar kits or sponsor text confusing OCR | Torso-region cropping, number-specific model |
| DRM blocks capture | Use clean feeds (B2B), not screen capture |
| Established competitors | Compete on price and simplicity for small broadcasters |

---

## 11. Roadmap

**Phase 0: Validation (1 to 2 weeks)**
- Collect 15 to 20 short test clips (wide, close, different kits and lighting).
- Run pre-made YOLO + tracking; check ID stability.

**Phase 1: Core pipeline on video files**
- Team classification, jersey OCR, voting, roster lookup, smoothing.
- Debug view with boxes, IDs, team, confidence, FPS.
- *Checkpoint:* measure jersey accuracy and label stability.

**Phase 2: Real-time and overlay**
- Screen capture input, transparent click-through overlay, label position option.
- *Checkpoint:* sustained 25+ FPS, subtle styling approved.

**Phase 3: Fine-tuning (only if needed)**
- Fine-tune detector and/or number classifier on failure cases.

**Phase 4: Service architecture**
- Stream ingest, GPU worker, metadata output, simple web player overlay demo.

**Phase 5: Pilot**
- Run on a small broadcaster's recorded match, then a live one. Collect feedback and accuracy data.

**Phase 6: Productise**
- Auth, billing, monitoring, roster management UI, documentation.

---

## 12. Evaluation and Success Metrics

- **Jersey-number accuracy:** % of labelled player-tracks with the correct number.
- **Label precision:** % of displayed names that are correct (prioritise this over recall).
- **Label coverage:** % of on-screen player time with a correct label shown.
- **ID stability:** identity switches per minute.
- **Smoothness:** label jitter (pixels/frame), subjective review.
- **Performance:** FPS and end-to-end latency.
- **Business:** pilot conversions, cost per match vs. price per match.

---

## 13. Open Questions to Decide

1. Primary target: consumer viewers, small broadcasters, or both?
2. Which leagues or competitions first (affects kits, camera styles, roster sources)?
3. How will rosters and lineups be supplied (CSV, Google Sheet, API)?
4. Is live-to-air latency a requirement, or is OTT-style delay acceptable?
5. Local-only processing or cloud processing for the first pilots?
6. Budget for GPU hosting during the pilot phase?
7. Languages and name-display style (full name, surname, number + surname)?

---

## 14. Immediate Next Steps

1. Use the plan-mode prompt in Cursor to get an architecture and milestone plan.
2. Gather the test clips and a sample `roster.csv`.
3. Build Phase 0 and Phase 1 on video files only.
4. Measure accuracy before adding screen capture or the overlay.
5. Decide, based on results, whether fine-tuning is needed.
6. Prepare a pitch demo video using rights-cleared footage.
