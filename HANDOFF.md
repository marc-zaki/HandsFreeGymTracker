# Hands-Free Gym Tracker · Handoff

The single file for tracking the project: status, how to run it, decisions, architecture, what is left and the product context. Update it at the end of every work session.

## Status

- **Last updated:** 2026-10-30
- **Phase 2** (10-mark rubric, `Phase_2/HCI Project (Phase II) Fall 2026.docx`): built and working end to end on a real iPhone + Mac.
- **Built:** all 9 screens (00 Login → 06 Review + Workout saved); phone camera → MediaPipe pose and hand gestures; Bluetooth login for any "<Name>’s iPhone"; DollarPy movement classification with "Wrong move"; socket hub with threads; recorded Zoe voice, tick sound and edge pulse as feedback.
- **Still simulated:** voice recognition (keys on the Mac remote). Everything else comes from the camera or Bluetooth.
- **Left:** see "What is left" below.

## Run it

Needs: Mac and iPhone on the same Wi-Fi; Python env `~/.conda/envs/HCI_Project` (Python 3.11 with mediapipe, opencv-python, dollarpy, bleak, websockets, numpy).

1. **Dev server:** `cd app && npm run dev` (HTTPS, port 5173).
2. **Engine:** `sh engine/start.sh` from the project root (starts the hub, Bluetooth login and pose tracking). `--show` opens a window with the camera and skeleton; `--record` saves each rep as a DollarPy template for the selected exercise.
3. **Phone:** open `https://Marcs-MacBook-Pro.local:5173` in Safari (or the home-screen app), tap **Tap to start**, allow the camera. Prop it up and stand about 2.5 m back.
4. **Remote (Mac):** open `https://localhost:5173/?remote`. Every button and key is relayed to the phone; the remote shows "Phone connected · <screen>". It is needed for voice (simulated) and as a backup for anything else.

URL options: `?screen=01` jumps to a screen, `?keys=g,u` replays key presses, `?camera` streams the laptop webcam instead of the phone's. Esc = previous screen.

**First-time setup on a new machine** (these are git-ignored):
- Certificate for HTTPS: `openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=Hands-Free Gym Tracker (dev)" -addext "subjectAltName=DNS:<mac-name>.local,DNS:localhost,IP:127.0.0.1,IP:<mac-ip>" -keyout app/.cert/key.pem -out app/.cert/cert.pem`, then `openssl x509 -in app/.cert/cert.pem -outform der -out app/.cert/HandsFreeGymTracker.cer`. Install the `.cer` on the iPhone (AirDrop → Settings → Profile Downloaded → Install) and turn it on under **Settings → General → About → Certificate Trust Settings**. Without it iOS blocks the live connection. Any other iPhone needs the same.
- MediaPipe models into `engine/models/`: `pose_landmarker_lite.task` (https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task) and `gesture_recognizer.task` (https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/latest/gesture_recognizer.task).
- Voice clips live in `app/public/voice/` (committed). New spoken text: add it to `app/src/voice-lines.json`, then `cd app && npm run voice` (macOS voice "Zoe (Premium)", override with `VOICE="…"`). Names of people logging in are recorded automatically by the engine.

## Project folder

| Path | What it is |
|---|---|
| `Phase_1/HCI_Phase_I.pdf` | Phase I report: design, HCI principles, PACT, scenario, survey |
| `Phase_2/` | Phase 2 rubric from the TAs |
| `src/` | TA lab material (Bluetooth, sockets, threads); git-ignored |
| `app/` | The PWA: `src/screens/*` (one file per screen), `src/events.ts` (event contract), `src/camera.ts` (phone camera → frames), `src/sim.ts` (Mac remote + keys), `src/ui.ts` (orb, pills, speech, sound, feedback), `vite.config.ts` (relay + bridge to the hub) |
| `engine/` | Python: `hub.py`, `link.py`, `bluetooth_id.py`, `pose.py`, `users.json` (optional overrides), `templates/` (DollarPy examples), `start.sh` |
| `PRODUCT.md` / `DESIGN.md` | Product record (impeccable reads it; copied at the end of this file) and the visual system |

## Decisions

| Decision | Why |
|---|---|
| PWA, not Flutter | One flow of 9 screens; demo is a URL; Flutter would need the same socket and adds nothing |
| Phone shows the UI (393×852, Phase I design); a Python engine on the Mac senses | Matches the Figma file and the TA labs (Bluetooth, sockets, threads, MediaPipe) |
| Phone camera, not the laptop webcam | Truer to the design (the phone is propped up and watches you); frames go to the Mac over Wi-Fi, processed and dropped |
| One JSON event contract for the remote and the engine | UI never changes whether an event is simulated or real |
| TCP socket hub (`hub.py`) with a thread per part; Vite dev server bridges phone ↔ hub | Lab 4; browsers cannot open raw sockets |
| Bluetooth login by device name, any "<Name>’s iPhone", closest first | macOS hides MACs; iPhones broadcast their name over BLE; no registration needed |
| DollarPy on 4 strokes (wrists, hip line, shoulder line), shoulder-relative | $P re-centres shapes, so the lines anchor "below vs above the shoulders" |
| Curl counts only with both arms | A one-arm curl or a hand wave must not count a rep |
| All speech is pre-recorded clips; chimes are generated WAVs; one `<audio>` unlocked by a tap | iOS mutes browser speech and Web Audio |
| Feedback = tick sound + edge pulse (+ `vibrate` on Android) | iOS gives web pages no haptics without a real touch; real haptics need a native wrapper |
| Voice recognition stays simulated | Not in the Phase 2 rubric |

## How it works now

```
iPhone (PWA)                         Mac
 camera frames ──WebSocket──► Vite dev server ──TCP──► hub.py ──► pose.py   (MediaPipe + DollarPy)
 screens, voice, sound  ◄───────────────┘  ◄────────────┘   └──► bluetooth_id.py (Bleak)
        ▲
 Mac remote (?remote) ─── same event contract (voice, simulated inputs)
```

**Event contract** (`app/src/events.ts`; the engine sends these as JSON)
- `login:found {name, device, mac, nearby?[]}`, closest phone first
- `voice {cmd}`, `voice:answer {text, confidence}` (simulated)
- `hand {x, y, shape}`: palm position (0..1 in the camera frame, ~12 per second, near screens only). The app draws it as a **hand cursor** (`app/src/cursor.ts`, mirrored) and screens point with it
- `gesture {g: thumbsUp|thumbsDown|palm|point}` from the camera; near screens only. **No swipes from the engine** (`Gestures.HORIZONTAL`/`VERTICAL = False`): they were misread as thumbs up and depended on frame rate. `swipeL/R/U/D` exist only as events the Mac remote's arrow keys send. **Every list is browsed by pointing:** the hand cursor (`hand {x,y}`, `app/src/cursor.ts`) held over a ◀ ▶ (or ▲ ▼) box steps it (`pointer()` helper: hold 0.6 s, then repeat; easy to stay on a target). **Poses** (thumbs up/down 0.5 s, point 0.3 s, open palm 1.0 s) fire only while the hand is held **still** (≤5% of the frame), so a moving hand is never a pose. The pointing hand shape never confirms anything; "point and hold 2 s" only starts an exercise while the cursor is on the focused card. The review screen cycles its flagged reps by itself every 3 s. Tuning: `Gestures.STILL`/`HOLD` in `engine/pose.py`; the engine's 5-second status line prints `hand frames` and the `biggest move`
- `distance {m}` from shoulder width (`pose.py --k` calibrates), `pose:still` (repeated each second while still), `bodyLost`
- `rep {move?, score?}` (DollarPy's verdict), `fault {kind}` (kneesOut mid-rep, depth), `move {exercise}` (wrong exercise)

**Exercises (4: curl, press, squat, push-up; lunge was dropped: too much movement for a phone to track).** Joint angles are measured in 3D from MediaPipe's world landmarks (view-independent: a squat seen from the front barely changes in 2D), positions in the image. Rules in `Reps` (`engine/pose.py`):
- **curl:** both elbows below 55° then both above 150°; one arm alone never counts
- **press:** both wrists at least 0.85 torso lengths above the shoulders with elbows extended, then back below 0.55 (racked at the shoulders); both arms
- **squat:** knee angle below 135° then above 158°; faults: `kneesOut` (knees closer together than the ankles, sent mid-rep), `depth` (never below 105°)
- **push-up:** elbow of the best-seen arm below 100° then above 150°, only in a side-on plank (`in_plank`), so standing arm movements never count. Get into plank straight after picking the card, side-on, ~2.5 m from the phone on the floor; distance switches to torso length while in a plank, and a body is "in view" if one shoulder and one hip are visible
- Every rep is cut from leaving the rest position to returning to it and sent to DollarPy as five paths (both wrists, both elbows, hip centre) relative to the shoulders and scaled by torso length. Record examples per exercise with `--record` (folders `engine/templates/<squat|curl|press|pushup>/`, git-ignored)
- **Check without a camera:** `~/.conda/envs/HCI_Project/bin/python engine/selftest.py` builds 3D skeletons doing each exercise and checks counting, no cross-counting, one-sided/partial movements, squat faults, DollarPy recognition and all 12 "Wrong move" pairs. **Check with the camera:** `sh engine/start.sh --show --debug` prints the angle being watched 4 times a second during a set (what the thresholds above are compared against)

**Context that changes the content:** distance → near/far layout and Step back meter; stillness → countdown; screen → which inputs count (no gestures during a set, no reps outside it); identity → name, voice lines and profile; movement classification → "Detected: …" and "Wrong move"; confidence → read-back and retry.

## Phase 2 rubric (10 marks)

| Item | Marks | Status |
|---|---|---|
| Scenario | 1 | Phase I §3.5 |
| PACT analysis | 1 | Phase I §3 |
| Survey & critical analysis | 1 | Survey in Phase I; **critical analysis to write later** |
| Implementation of Figma interface | 1 | Done: the PWA (`app/`) |
| MediaPipe skeleton + DollarPy classification | 1 | Done: `engine/pose.py` (templates are recorded live with `--record`; none are stored in git) |
| Bluetooth to capture user ID and discover | 1 | Done: `engine/bluetooth_id.py` |
| Socket programming between parts | 1 | Done: `engine/hub.py` (TCP + threads) and the bridge in `app/vite.config.ts` |
| Load different content based on context | 2 | Done: see "Context that changes the content" |

## What is left

- [ ] **Survey critical analysis** (writing; do later)
- [ ] DollarPy examples (none stored; `engine/templates/` is git-ignored): record them live with `--record` — ~5 reps each of the exercises to classify. Until then reps are counted but not classified
- [ ] Re-check real-body tuning on a fresh run: distance calibration (`--k`), rep thresholds, gesture hold times
- [ ] Commit and push (GitHub link goes on the cover sheet: github.com/marc-zaki/HandsFreeGymTracker)
- [ ] Optional: a form check for curls (elbows drifting forward) so the camera produces a correction without squats
- [ ] Later phases: real speech recognition (Vosk for the seven commands, then spoken numbers and names; plan: `engine/voice.py` as a fourth hub part, muted while the app speaks), Arabic, real haptics (native wrapper), Android login

## Known limits and open questions

- **Android phones cannot log in:** they usually do not advertise a name over Bluetooth LE (only Classic Bluetooth, which macOS cannot scan from Python). Another iPhone works once the certificate is installed and trusted.
- **iOS haptics:** unavailable to web pages without a real touch; the tick sound and edge pulse replace them.
- **Voice is simulated** (real recognition is a later phase): use the remote (A clear answer, M unsure, Q lost in noise, Y/N/B/P/S/D/X commands). **Setup needs no keyboard:** height and weight use the hand picker (starts at 170 cm / 70 kg): **point the hand cursor at the ▲ or ▼ box** and the number steps (first after 0.6 s on the arrow, then every 0.45 s; after 5 steps in a row, about 3 s, each step is ×3). Tune `DWELL_MS`, `REPEAT_MS`, `FAST_AFTER`, `FAST_BY`, `STAY_MARGIN` at the top of `app/src/screens/setup.ts`; thumbs up picks; open palm (held 1 s) goes back. Position, not swipe speed, because swipes were unreliable at the camera's frame rate. The cursor also shows at once whether the camera sees the hand.
- **Installed app strip:** on iOS the strip below an installed web app is drawn by the system.
- A PWA cannot be launched by "Hey Siri" (Phase I assumed a native app).
- Bluetooth range: login needs the phone within about −65 dBm (`bluetooth_id.py --rssi`); a locked phone stops advertising.

---

## Product context (copy of PRODUCT.md)

Canonical file: `PRODUCT.md`. When it changes, re-copy it here.

### Platform

web

Installable PWA, used on a phone (reference device: iPhone 16, 6.1", 393 × 852 pt), portrait, propped on the floor or a bench.

### Stack

Delegated, two parts. **The PWA** (Vite + TypeScript, no UI framework, in `app/`) runs on the phone: it shows the screens, plays the voice, and streams the front camera as small JPEG frames. **The engine** (Python 3.11, in `engine/`) runs on a laptop and does the sensing, following the TA labs: a socket hub with threads (`hub.py`), Bluetooth login (`bluetooth_id.py`, Bleak), and MediaPipe pose and hand tracking plus DollarPy movement classification (`pose.py`). The Vite dev server bridges the two over a TCP socket and a WebSocket, using one JSON event contract shared with the Mac remote. iOS only gives web pages the camera over HTTPS, so the dev server uses a self-signed certificate. Spoken lines are pre-recorded clips because iOS mutes browser speech. PWA chosen over Flutter: one flow of nine screens, demo by URL, and Flutter would need the same socket.

### Users

Gym-goers aged about 18 to 35, beginner to intermediate, training without a coach. Hands are on a bar or dumbbells, sweaty or chalked; they are out of breath after a set; they can only glance at the screen for under a second mid-rep. Familiar with phone gestures, new to point-and-hold and gesture control. Some feel self-conscious talking to a phone in public. Users in Egypt may answer in Arabic, English or a mix, often saying numbers in Arabic.

Job: finish a workout with good form and an accurate record, without touching the phone.

### Product Purpose

A phone app (Hands-Free Gym Tracker) that is propped up and never touched. It counts reps and checks form with the front camera, and is controlled by voice, hand gestures and body position. Success: accurate rep counts, actionable form corrections mid-set, and a saved per-set record, all with zero touches.

Course context: CS484 Human Computer Interaction, Fall 2026 group project. Phase I (design, HCI principles, PACT, survey) is complete; Phase II (graded on a 10-mark rubric) adds the real sensing: MediaPipe and DollarPy, Bluetooth, sockets and context-aware content. Later phases compare voice vs gesture on speed and errors.

### Positioning

Fully touch-free operation designed around two reading distances (near ~1 m, far ~2.5 m) and a hands-busy body, with every confirm/select action available by both voice and gesture so the two techniques can be compared.

### Operating Context

- Shared, loud, brightly lit gym floor: music and dropped plates cause speech failures; windows can silhouette the user; mirrors and passers-by add extra bodies; needs about 2.5 m of clear floor. Home workouts are a secondary context.
- Flow of one workout, nine screens: 00 Login (hands-free: the closest phone named "<Name>’s iPhone" in Bluetooth range, with ◀ ▶ arrows, pointed at with the hand cursor, to choose between several), 01 Voice setup, 01b Not understood, 02 Pick exercise, 03 Step back, 03b Ready (countdown), 04 Live set, 05 Rest, 06 Set review.
- Set loop (position, set, rest, review) repeats 10 to 20 times a session; sets last 30 to 60 s, rest 60 to 120 s. The set loop is where speed matters.
- Near/far layout switches by body height in frame, with hysteresis (far beyond 1.8 m for 1 s, near within 1.4 m for 1 s).
- Many gyms forbid filming other members: the replay stores the tracked skeleton, never video.

### Capabilities and Constraints

- Inputs: voice answers (name, height, weight, exercise; near only); voice commands "yes", "no", "back", "pause", "skip", "done", "next set" (near and far); a hand cursor you point with (arrows on every list, point-and-hold 2 s on the exercise card), thumbs up/down, open palm (near only); step in, step out, hold still (far only). The far layout never depends on hand gestures. **Real in Phase 2:** hands and body (camera → MediaPipe), distance, stillness, reps, form faults, movement classification, Bluetooth login. **Simulated in Phase 2:** voice recognition (keys on the Mac remote).
- During a set hand gestures are ignored; only "pause", "skip", "done" are accepted.
- Height and weight are set with a hands-free number picker: a hand cursor follows the palm, pointing it at the up or down box repeats the number (faster the longer you hold), thumbs up picks; it starts at a typical value, and spoken numbers arrive with real voice in a later phase.
- Speech confidence: under 60% re-ask with a simpler prompt; 60 to 85% read the value back; after 3 misses offer a number picker operated by pointing.
- A voice command interrupts the app's speech and is acted on at once (barge-in); keeping the microphone from hearing the app is the speech engine's job. Corrections limited to one per rep, on screen at least 1.5 s. Thumbs up counts after a 500 ms hold. Dwell arms after 300 ms stillness; timings in seconds, not frames.
- Tracks only the largest body. Leaving the frame pauses and keeps counted reps.
- Exercise rules are joint-angle definitions (e.g. a bicep curl rep: both elbows from above 150° to below 55° and back; one arm alone does not count). DollarPy classifies each rep as squat, curl, press or push-up from the paths of the wrists, elbows and hips; reps of a different exercise than the selected one raise a "Wrong move" correction.
- Constraints: the laptop and phone share Wi-Fi; camera frames (480 px, 12 fps) are processed on the laptop and dropped, never stored. A long session with the camera streaming drains the phone battery and warms it. iOS plays only media-element audio and gives web pages no haptics without a real touch, so feedback is recorded voice, a tick sound and an edge pulse.
- Login: the engine scans Bluetooth LE; any phone named "<Name>’s iPhone" logs in as <Name>, closest first. macOS hides MAC addresses, so the device UUID is the ID. Android phones usually do not advertise a name over BLE and are not discoverable this way.
- Open decisions: real speech recognition (voice is simulated in Phase 2); hands-free launch on a PWA (Phase I assumed "Hey Siri, open Gym Tracker" on a native app); Arabic and mixed-language speech (current design assumes English); real haptics on iPhone (needs a native wrapper, e.g. Capacitor).

### Brand Commitments

- Name: Hands-Free Gym Tracker.
- Phase I design (Figma file "Hands-Free Gym Tracker · Mobile") is the committed reference, including its distance-based type scales, one-meaning-per-colour state system and shape semantics (pill = gesture to make, rounded rectangle = target to point at). These are recorded in Phase_1/HCI_Phase_I.pdf.
- Voice: short, plain commands; on-screen instructions at far distance are two words, the rest is spoken.

### Evidence on Hand

- Phase_1/HCI_Phase_I.pdf: application design, Lab 2 principle mapping (43 pins across eight screens), PACT analysis, user scenario, survey.
- No real users, testimonials, benchmarks or measured accuracy data yet; do not fabricate them.

### Product Principles

1. Never require a touch: every action has a voice or body path, and every confirm/select has both voice and gesture.
2. Nothing during a set needs the user to look or answer; feedback is both shown and spoken.
3. Design for the distance it is read from: near and far are separate layouts of the same flow.
4. Prevent errors before recovering from them: show the parsed value, arm before selecting, start only when still and in zone.
5. Respect the room: track one person, store skeletons not video.

### Accessibility & Inclusion

- Text sizes keep capitals at about 16.6 arcminutes at their reading distance, above the ANSI/HFES 100 minimum of 16.
- Never colour alone: form faults use ring, label and arrow (about 1 in 12 men have red-green colour deficiency).
- Every spoken cue also appears on screen (earbuds, noise); every gesture has a voice alternative (cultural meaning of thumbs up, arm fatigue).
- Pointing works from hip height; framing calibrates to user height.
