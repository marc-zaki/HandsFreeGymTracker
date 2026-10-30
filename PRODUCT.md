# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

Installable PWA, used on a phone (reference device: iPhone 16, 6.1", 393 × 852 pt), portrait, propped on the floor or a bench.

## Stack

Delegated: Vite + TypeScript PWA, no UI framework, in `app/` (`src/` holds the TA lab material). The PWA runs on the phone and is UI only in Phase 2: all inputs are simulated by a keyboard map and dev panel. Sensing later moves to a Python engine on a laptop, following the TA labs (Bluetooth scan, threads, sockets, MediaPipe), which pushes JSON events to the phone over a WebSocket on the same Wi-Fi. The simulator and the engine emit the same event contract, so the UI does not change when the engine arrives. PWA chosen over Flutter: one flow of nine screens, demo by URL, and Flutter would need the same socket.

## Users

Gym-goers aged about 18 to 35, beginner to intermediate, training without a coach. Hands are on a bar or dumbbells, sweaty or chalked; they are out of breath after a set; they can only glance at the screen for under a second mid-rep. Familiar with phone gestures, new to point-and-hold and gesture control. Some feel self-conscious talking to a phone in public. Users in Egypt may answer in Arabic, English or a mix, often saying numbers in Arabic.

Job: finish a workout with good form and an accurate record, without touching the phone.

## Product Purpose

A phone app (Hands-Free Gym Tracker) that is propped up and never touched. It counts reps and checks form with the front camera, and is controlled by voice, hand gestures and body position. Success: accurate rep counts, actionable form corrections mid-set, and a saved per-set record, all with zero touches.

Course context: CS484 Human Computer Interaction, Fall 2026 group project (Phase I complete: design, HCI principles, PACT, survey). Later phases compare voice vs gesture on speed and errors.

## Positioning

Fully touch-free operation designed around two reading distances (near ~1 m, far ~2.5 m) and a hands-busy body, with every confirm/select action available by both voice and gesture so the two techniques can be compared.

## Operating Context

- Shared, loud, brightly lit gym floor: music and dropped plates cause speech failures; windows can silhouette the user; mirrors and passers-by add extra bodies; needs about 2.5 m of clear floor. Home workouts are a secondary context.
- Flow of one workout, nine screens: 00 Login (hands-free, by Bluetooth recognition of the user's phone), 01 Voice setup, 01b Not understood, 02 Pick exercise, 03 Step back, 03b Ready (countdown), 04 Live set, 05 Rest, 06 Set review.
- Set loop (position, set, rest, review) repeats 10 to 20 times a session; sets last 30 to 60 s, rest 60 to 120 s. The set loop is where speed matters.
- Near/far layout switches by body height in frame, with hysteresis (far beyond 1.8 m for 1 s, near within 1.4 m for 1 s).
- Many gyms forbid filming other members: the replay stores the tracked skeleton, never video.

## Capabilities and Constraints

- Inputs: voice answers (name, height, weight, exercise; near only); voice commands "yes", "no", "back", "pause", "skip", "done", "next set" (near and far); point-and-hold 2 s, swipe, thumbs up/down, open palm (near only); step in, step out, hold still (far only). The far layout never depends on hand gestures.
- During a set hand gestures are ignored; only "pause", "skip", "done" are accepted.
- Speech confidence: under 60% re-ask with a simpler prompt; 60 to 85% read the value back; after 3 misses offer a number picker operated by pointing.
- Mic closes while the app speaks so it never transcribes itself. Corrections limited to one per rep, on screen at least 1.5 s. Thumbs up counts after a 500 ms hold. Dwell arms after 300 ms stillness; timings in seconds, not frames.
- Tracks only the largest body. Leaving the frame pauses and keeps counted reps.
- Exercise rules are joint-angle definitions (e.g. bicep curl rep: elbow from above 160° to below 40°).
- Constraints: an hour of camera plus two models drains battery and heats the phone, lowering frame rate. Basement gyms have weak signal, so on-device recognition is preferred.
- Login: the engine recognises a registered phone's Bluetooth MAC in range and loads that profile; the user confirms by voice or thumbs up. Simulated in Phase 2.
- Open decisions: Bluetooth MAC randomisation on modern phones (pairing may be needed); hands-free launch on a PWA (Phase I assumed "Hey Siri, open Gym Tracker" on a native app); Arabic and mixed-language speech support (current design assumes English); browser support for on-device speech recognition.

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
