# Hands-Free Gym Tracker · Handoff

The single file for tracking the project: status, decisions, plan, todos and product context. Update it at the end of every work session.

## Status

- **Last updated:** 2026-10-30
- **Phase:** 2 (UI only, no backend), due week 6.
- **Phase 2 brief:** not yet sent by the TAs. When it arrives, put it in `Phase_2/` and check the todo list below against it.
- **Code:** `app/` scaffolded; all screens done (00 → 06 + Workout saved). Phase 2 UI is feature-complete; remaining work is polish and the TA brief. Run `cd app && npm run dev`, open the URL on the phone (same Wi-Fi) or on a laptop; the simulator panel shows at ≥900px wide, or press ` (backtick), or add `?dev`. `?keys=g,u` replays key presses (for demos/screenshots). `?screen=01` jumps to a screen. Esc goes back one screen.
- **Next:** check on the real phone, `/impeccable audit` + `polish`, then reconcile with the TA brief when it arrives.
- **Sound:** iOS mutes the browser's own speech and Web Audio, so every spoken line is a pre-recorded clip (`app/public/voice/*.mp3`, made with macOS `say` in "Zoe (Premium)" by `npm run voice` from `app/src/voice-lines.json`) and chimes are generated WAVs, all played through one `<audio>` element. The phone opens on "Tap to turn on sound"; that tap unlocks it. **New spoken text must be added to `voice-lines.json` and `npm run voice` re-run**, otherwise it falls back to the browser voice (silent on iOS; the phone logs `no clip for …`).
- **Demo setup (Mac as remote):** run `cd app && npm run dev` on the Mac. Phone (same Wi-Fi): open `http://<mac-ip>:5173` or the installed PWA. Mac: open `http://localhost:5173/?remote` — every key or click is relayed to the phone through the Vite dev server (`app/vite.config.ts`, channels `sim:event`, `sim:back`, `sim:screen`, `sim:hello`), and the remote shows which screen the phone is on. Dev server only; `npm run build` output has no relay.
- **iOS simulator (dropped, too slow):** Xcode → Open Developer Tool → Simulator, Safari → `localhost:5173/?dev`. Turn off I/O → Keyboard → Connect Hardware Keyboard to drive it from the Mac keys. Installed on iOS, the strip below the app is drawn by iOS and can't be painted.

## Project folder

| Path | What it is |
|---|---|
| `Phase_1/HCI_Phase_I.pdf` | Phase I report: design, HCI principles, PACT, scenario, survey |
| `src/` | TA lab material: `Lab 3.pptx` (Bluetooth), `Lab 4.pptx` (sockets, threads), `Pybluez2 Bluetooth.py`, `Bleak Bluetooth.py`, `serverPython.ipynb`, `clientPython.ipynb`, `Threads.ipynb` |
| `app/` | The PWA (to be created) |
| `Phase_2/` | Phase 2 brief from the TAs (pending) |
| `DESIGN.md` | Visual system: tokens, type scales, components, do's and don'ts |
| `PRODUCT.md` | Canonical product record (impeccable reads it); copied at the end of this file |
| `.impeccable/` | Design-hook config |
| `.claude/skills/` | Project skills (animation, apple-design, emil-design-eng, prototype…) |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-10-30 | PWA, not Flutter | A single flow of 9 screens; demo is a URL; Flutter would need the same socket and adds nothing |
| 2026-10-30 | UI runs on the phone (393×852), keeping the Phase I design | Matches the Figma file and the type scales tuned for distance |
| 2026-10-30 | Phase 2 inputs are simulated | Phase 2 is UI only; the simulator is reliable in a loud demo room |
| 2026-10-30 | Vite + TypeScript, no framework, in `app/` | Small surface; `src/` is already taken by the TA material |
| 2026-10-30 | Hands-free login by Bluetooth recognition (screen 00) | Matches the TAs' Lab 3 (Bluetooth for attendance/location) |
| 2026-10-30 | Future engine is Python on the laptop, talking to the phone over a WebSocket with JSON | Follows the TA labs (threads, sockets); browsers can't do raw TCP or a Bluetooth scan without a tap |

## TA material explained (`src/`)

- **Bluetooth (Lab 3):** each script scans nearby devices and prints name + MAC address. A MAC is a unique device ID, so a registered phone in range tells the laptop who walked up, which gives hands-free login.
- **Sockets (Lab 4):** a server listens on a port; a client connects and receives messages. This is how the detecting program tells the screen what happened.
- **Threads (Lab 4):** run several tasks at once (Bluetooth scan, camera, socket) without one blocking the others; a `Lock` stops them clashing.

```
Python on the laptop (threads)          Phone PWA (Phase 2 builds this)
 ├─ Bluetooth scan  ──┐
 ├─ Camera + MediaPipe├─ WebSocket (JSON) → screens react
 └─ Speech          ──┘
```

## Architecture (`app/`)

- `index.html`, `manifest.webmanifest`, a service worker (for installability)
- `src/main.ts`: state machine for screens 00 → 06
- `src/events.ts`: the event contract (below), shared by the simulator and the future engine
- `src/sim.ts`: keyboard map and a toggleable dev panel that emit events; includes the engine address field
- `src/socket.ts`: WebSocket client stub, `ws://<laptop-ip>:<port>`
- `src/styles.css`:
  - tokens: onyx background, green, amber, red, cyan, blue
  - far type scale: 300 / 140 / 100 pt
  - near type scale: 112 / 56 / 40 pt
  - the colour state border

**Event contract**
Defined in `app/src/events.ts`; the engine sends these as JSON.
- `login:found {name, device, mac}`
- `voice {cmd: yes|no|back|pause|skip|done|nextSet}`
- `voice:answer {text, confidence}`
- `gesture {g: thumbsUp|thumbsDown|palm|swipeL|swipeR|point}`
- `distance {m}`
- `pose:still`
- `rep`
- `fault {kind}`
- Simulator answer keys: A clear (94%), M unsure (72%), Q lost in noise (40%); they send `voice:answer` with text `demo`, which the screen swaps for a sample value.
- `bodyLost`

## Todo

### Setup
- [x] Vite + TypeScript scaffold in `app/`
- [x] Manifest, icon (SVG), service worker (network-first, cache fallback)
- [x] Design tokens and both type scales (`app/src/styles.css`); fonts Barlow + Barlow Condensed, self-hosted. Phase I font unknown: swap here if the Figma uses another.
- [x] DESIGN.md recorded (north star: The Scoreboard)

### Shared components
- [x] Microphone orb (idle, listening, processing, speaking, error) — `app/src/ui.ts`
- [x] Dwell ring (armed after 300 ms, fills 2 s, drains on cancel)
- [x] Gesture pill
- [x] Colour state border (`setFrame`)
- [x] Form band (correction band on 04)
- [x] Step bar
- [x] Page dots and rep dots

### Screens
- [x] 00 Login: "Looking for your phone" → recognised profile → confirm by yes/thumbs up; no/thumbs down/palm rejects that device
- [x] 01 Voice setup: name (pre-filled from the phone), height, weight; step bar; ≥85% shows value + Yes/No, 60–85% amber and read back, back/palm returns a step
- [x] 01b Not understood: red frame and card with what to say instead, "Try 2 of 3"; after 3 misses a point-to-pick number picker (swipe to change, thumbs up to pick)
- [x] 02 Pick exercise: 5 cards (stick-figure poses in `app/src/exercises.ts`), page dots, facing label; start by thumbs up, saying the name, or point-and-hold 2 s on the focused card (dwell ring, swipe cancels); palm/"back" = previous screen
- [x] 03 Step back: far layout, "Step back"/"Step in" + metres to move + zone meter; enters 03b inside 2.2–2.8 m
- [x] 03b Ready: skeleton, "Hold still"; holding still starts 3, 2, 1 with chimes; leaving the zone/frame cancels
- [x] 04 Live set: 300pt count, 10 rep dots coloured per rep, correction band (Knees out red / Go lower amber, icon + label + colour, spoken, ≥1.5 s), chime per rep, pause by voice or leaving frame, done/skip/10th rep → rest
- [x] 05 Rest: 90 s ring timer, form %, chevrons = walk closer; closer than 1.4 m for 1 s → 06; skip/next set or timer end → 03b
- [x] 06 Set review: Set N, form/reps/tempo, rep strip (icons, not colour alone), skeleton replay of flagged reps (swipe between, point-and-hold or Play to replay), next set; palm/"done" → confirm End → Workout saved; farther than 1.8 m for 1 s → back to 05

### Behaviour
- [x] Near/far switch 05 ↔ 06 with the 1.4 / 1.8 m gap, held 1 s
- [x] Gestures ignored during a set (only pause, skip, done)
- [x] Leaving the frame pauses the set and keeps the reps
- [x] Pointing number picker after 3 misses
- [x] Spoken cues paired with on-screen text; a voice command interrupts the app's speech (barge-in) and is acted on at once. Keeping the mic from hearing the app is the engine's job (Phase 3).

### Simulation
- [x] Key map and dev panel (`app/src/sim.ts`)
- [x] ~~Scripted demo~~ dropped: the demo is driven live from the remote

### Engine bridge (prep only, not needed for Phase 2)
- [ ] WebSocket client stub
- [ ] Short Python example server based on the Lab 4 socket code

### Quality
- [x] Contrast checks; never colour alone (impeccable detector clean on every screen)
- [x] Reduced motion: movement stops, progress (dwell ring, rest timer) keeps going
- [x] Tested on a real iPhone over Wi-Fi
- [x] Installability: PNG icons 180/192/512 + maskable, manifest `standalone` (Lighthouse 12 dropped its PWA audit, so checked by hand)
- [x] Audit + polish: review screen fits short phones (stats in a row, side-by-side replay), live-region announcements on 04, sound gate only on touch devices

### Pending
- [ ] TAs send the Phase 2 brief → `Phase_2/` → reconcile this list

## Open questions

- Haptics on iPhone: web pages can't trigger them without a real touch, and inputs come from the camera/mic/remote. Phase 2 uses a tick sound + edge pulse (and `navigator.vibrate` on Android). Real iOS haptics need a native wrapper (e.g. Capacitor).

- How a PWA launches hands-free (Phase I used "Hey Siri")
- Arabic and mixed-language speech
- Speech recognition on the device itself
- Modern phones randomise their Bluetooth MAC address; login may need a paired device

---

## Product context (copy of PRODUCT.md)

Canonical file: `PRODUCT.md`. When it changes, re-copy it here.


### Platform

web

Installable PWA, used on a phone (reference device: iPhone 16, 6.1", 393 × 852 pt), portrait, propped on the floor or a bench.

### Stack

Delegated: Vite + TypeScript PWA, no UI framework, in `app/` (`src/` holds the TA lab material). The PWA runs on the phone and is UI only in Phase 2: all inputs are simulated by a keyboard map and dev panel. Sensing later moves to a Python engine on a laptop, following the TA labs (Bluetooth scan, threads, sockets, MediaPipe), which pushes JSON events to the phone over a WebSocket on the same Wi-Fi. The simulator and the engine emit the same event contract, so the UI does not change when the engine arrives. PWA chosen over Flutter: one flow of nine screens, demo by URL, and Flutter would need the same socket.

### Users

Gym-goers aged about 18 to 35, beginner to intermediate, training without a coach. Hands are on a bar or dumbbells, sweaty or chalked; they are out of breath after a set; they can only glance at the screen for under a second mid-rep. Familiar with phone gestures, new to point-and-hold and gesture control. Some feel self-conscious talking to a phone in public. Users in Egypt may answer in Arabic, English or a mix, often saying numbers in Arabic.

Job: finish a workout with good form and an accurate record, without touching the phone.

### Product Purpose

A phone app (Hands-Free Gym Tracker) that is propped up and never touched. It counts reps and checks form with the front camera, and is controlled by voice, hand gestures and body position. Success: accurate rep counts, actionable form corrections mid-set, and a saved per-set record, all with zero touches.

Course context: CS484 Human Computer Interaction, Fall 2026 group project (Phase I complete: design, HCI principles, PACT, survey). Later phases compare voice vs gesture on speed and errors.

### Positioning

Fully touch-free operation designed around two reading distances (near ~1 m, far ~2.5 m) and a hands-busy body, with every confirm/select action available by both voice and gesture so the two techniques can be compared.

### Operating Context

- Shared, loud, brightly lit gym floor: music and dropped plates cause speech failures; windows can silhouette the user; mirrors and passers-by add extra bodies; needs about 2.5 m of clear floor. Home workouts are a secondary context.
- Flow of one workout, nine screens: 00 Login (hands-free, by Bluetooth recognition of the user's phone), 01 Voice setup, 01b Not understood, 02 Pick exercise, 03 Step back, 03b Ready (countdown), 04 Live set, 05 Rest, 06 Set review.
- Set loop (position, set, rest, review) repeats 10 to 20 times a session; sets last 30 to 60 s, rest 60 to 120 s. The set loop is where speed matters.
- Near/far layout switches by body height in frame, with hysteresis (far beyond 1.8 m for 1 s, near within 1.4 m for 1 s).
- Many gyms forbid filming other members: the replay stores the tracked skeleton, never video.

### Capabilities and Constraints

- Inputs: voice answers (name, height, weight, exercise; near only); voice commands "yes", "no", "back", "pause", "skip", "done", "next set" (near and far); point-and-hold 2 s, swipe, thumbs up/down, open palm (near only); step in, step out, hold still (far only). The far layout never depends on hand gestures.
- During a set hand gestures are ignored; only "pause", "skip", "done" are accepted.
- Speech confidence: under 60% re-ask with a simpler prompt; 60 to 85% read the value back; after 3 misses offer a number picker operated by pointing.
- Mic closes while the app speaks so it never transcribes itself. Corrections limited to one per rep, on screen at least 1.5 s. Thumbs up counts after a 500 ms hold. Dwell arms after 300 ms stillness; timings in seconds, not frames.
- Tracks only the largest body. Leaving the frame pauses and keeps counted reps.
- Exercise rules are joint-angle definitions (e.g. bicep curl rep: elbow from above 160° to below 40°).
- Constraints: an hour of camera plus two models drains battery and heats the phone, lowering frame rate. Basement gyms have weak signal, so on-device recognition is preferred.
- Login: the engine recognises a registered phone's Bluetooth MAC in range and loads that profile; the user confirms by voice or thumbs up. Simulated in Phase 2.
- Open decisions: Bluetooth MAC randomisation on modern phones (pairing may be needed); hands-free launch on a PWA (Phase I assumed "Hey Siri, open Gym Tracker" on a native app); Arabic and mixed-language speech support (current design assumes English); browser support for on-device speech recognition.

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
