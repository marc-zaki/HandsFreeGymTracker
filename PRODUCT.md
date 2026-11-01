# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

Installable PWA, used on a phone (reference device: iPhone 16, 6.1", 393 × 852 pt), portrait, propped on the floor or a bench.

## Stack

Delegated, two parts. **The PWA** (Vite + TypeScript, no UI framework, in `app/`) runs on the phone: it shows the screens, plays the voice, and streams the front camera as small JPEG frames. **The engine** (Python 3.11, in `engine/`) runs on a laptop and does the sensing, following the TA labs: a socket hub with threads (`hub.py`), Bluetooth login (`bluetooth_id.py`, Bleak), and MediaPipe pose and hand tracking plus DollarPy movement classification (`pose.py`). The Vite dev server bridges the two over a TCP socket and a WebSocket, using one JSON event contract shared with the Mac remote. iOS only gives web pages the camera over HTTPS, so the dev server uses a self-signed certificate. Spoken lines are pre-recorded clips because iOS mutes browser speech. PWA chosen over Flutter: one flow of nine screens, demo by URL, and Flutter would need the same socket.

## Users

Gym-goers aged about 18 to 35, beginner to intermediate, training without a coach. Hands are on a bar or dumbbells, sweaty or chalked; they are out of breath after a set; they can only glance at the screen for under a second mid-rep. Familiar with phone gestures, new to point-and-hold and gesture control. Some feel self-conscious talking to a phone in public. Users in Egypt may answer in Arabic, English or a mix, often saying numbers in Arabic.

Job: finish a workout with good form and an accurate record, without touching the phone.

## Product Purpose

A phone app (Hands-Free Gym Tracker) that is propped up and never touched. It counts reps and checks form with the front camera, and is controlled by voice, hand gestures and body position. Success: accurate rep counts, actionable form corrections mid-set, and a saved per-set record, all with zero touches.

Course context: CS484 Human Computer Interaction, Fall 2026 group project. Phase I (design, HCI principles, PACT, survey) is complete; Phase II (graded on a 10-mark rubric) adds the real sensing: MediaPipe and DollarPy, Bluetooth, sockets and context-aware content. Later phases compare voice vs gesture on speed and errors.

## Positioning

Fully touch-free operation designed around two reading distances (near ~1 m, far ~2.5 m) and a hands-busy body, with every confirm/select action available by both voice and gesture so the two techniques can be compared.

## Operating Context

- Shared, loud, brightly lit gym floor: music and dropped plates cause speech failures; windows can silhouette the user; mirrors and passers-by add extra bodies; needs about 2.5 m of clear floor. Home workouts are a secondary context.
- Flow of one workout, nine screens: 00 Login (hands-free: the closest phone named "<Name>’s iPhone" in Bluetooth range, with ◀ ▶ arrows, pointed at with the hand cursor, to choose between several), 01 Voice setup, 01b Not understood, 02 Pick exercise, 03 Step back, 03b Ready (countdown), 04 Live set, 05 Rest, 06 Set review.
- Set loop (position, set, rest, review) repeats 10 to 20 times a session; sets last 30 to 60 s, rest 60 to 120 s. The set loop is where speed matters.
- Near/far layout switches by body height in frame, with hysteresis (far beyond 1.8 m for 1 s, near within 1.4 m for 1 s).
- Many gyms forbid filming other members: the replay stores the tracked skeleton, never video.

## Capabilities and Constraints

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

## Brand Commitments

- Name: Hands-Free Gym Tracker.
- Phase I design (Figma file "Hands-Free Gym Tracker · Mobile") is the committed reference, including its distance-based type scales, one-meaning-per-colour state system and shape semantics (pill = gesture to make, rounded rectangle = target to point at). These are recorded in Phase_1/HCI_Phase_I.pdf.
- Voice: short, plain commands; on-screen instructions at far distance are two words, the rest is spoken.

## Evidence on Hand

- Phase_1/HCI_Phase_I.pdf: application design, Lab 2 principle mapping (43 pins across eight screens), PACT analysis, user scenario, survey.
- No real users, testimonials, benchmarks or measured accuracy data yet; do not fabricate them.

## Product Principles

1. Never require a touch: every action has a voice or body path, and every confirm/select has both voice and gesture.
2. Nothing during a set needs the user to look or answer; feedback is both shown and spoken.
3. Design for the distance it is read from: near and far are separate layouts of the same flow.
4. Prevent errors before recovering from them: show the parsed value, arm before selecting, start only when still and in zone.
5. Respect the room: track one person, store skeletons not video.

## Accessibility & Inclusion

- Text sizes keep capitals at about 16.6 arcminutes at their reading distance, above the ANSI/HFES 100 minimum of 16.
- Never colour alone: form faults use ring, label and arrow (about 1 in 12 men have red-green colour deficiency).
- Every spoken cue also appears on screen (earbuds, noise); every gesture has a voice alternative (cultural meaning of thumbs up, arm fatigue).
- Pointing works from hip height; framing calibrates to user height.
