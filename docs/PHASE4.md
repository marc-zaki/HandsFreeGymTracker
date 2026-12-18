# Phase IV · Hands-Free Gym Tracker

What was added, how to run it, the demo, and who studies which file.

## Rubric → code (each person studies their row; TAs ask about the code)

| Rubric item | Marks | Files | Studied by |
|---|---|---|---|
| CRUD content based on context + context service (Scenario 1) | 2 | `engine/profiles.py`, `app/src/adapt.ts` (onProfile), `app/src/screens/login.ts`, `setup.ts`, `live.ts`, `review.ts` (Delete) | Marc |
| Display AR objects | 2 | `unity/Assets/Scripts/HubClient.cs`, `GymMirror.cs`, `unity/README.md` | Androws |
| Object detection & tracking (YOLO) | 1 | `engine/vision.py` (main: `model.track`) | Muhammad |
| $1 action recognition, objects and skeleton | 1 | `engine/vision.py` (ObjectInput, ObjectMoves), `engine/pose.py` (Moves) | Muhammad |
| User ID by face identification | 1 | `engine/face.py` (identify), `app/src/screens/login.ts` (checkFace) | Shahd |
| Facial expression + adaptive interface | 1 | `engine/face.py` (DeepFace), `app/src/adapt.ts` (onEmotion) | Shahd |
| Gaze heatmap + adaptive interface | 2 | `engine/gaze.py`, `app/src/adapt.ts` (onGaze, onScreen, looksTop) | Susanna |
| Record experiments for 5 users | 1 | `engine/study.py` → `Paper/experiments/trials.csv` | everyone |
| ANOVA | 2 | `Paper/experiments/anova.py` | Marc |
| Heuristic evaluation | 1 | Paper, Table "Consolidated heuristic evaluation" | Susanna |

Shared plumbing everyone should be able to explain: `engine/hub.py` (one thread per part; who gets
frames, events, screen and mode messages), `engine/link.py`, `engine/part.py`, `app/src/events.ts`.

## Install (Mac, once)
```
conda activate HCI_Project
conda install -c conda-forge dlib          # before face_recognition
pip install -r engine/requirements.txt
curl -L -o engine/models/face_landmarker.task https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
cd app && npm run voice                    # records the two new spoken lines
```
Enrol each team member's face (stand at the phone on the login screen, one at a time):
`python engine/face.py --enrol Marc` (the name must match the "<Name>’s iPhone" Bluetooth name).
Or put a clear photo in `engine/faces/<Name>.jpg`.

Record object action templates ($1), about 5 of each, with the stand-in object in hand:
`python engine/vision.py --record curl`, then `--record press`, then `--record raise` (Ctrl+C between).

**YOLO object:** COCO has no dumbbell. Default is `bottle` (hold a water bottle as the "dumbbell").
With a custom model: `MODEL=best.pt OBJECTS=dumbbell sh engine/start.sh`.

## Run
1. `cd app && npm run dev`
2. `sh engine/start.sh` (prints the Mac's Wi-Fi IP for Unity). Leave parts out with `SKIP="gaze"`.
3. Phone: open the app as in Phase II. Mac remote: `https://localhost:5173/?remote` (new keys under
   "Phase IV": Z face, E/T/5 emotions, 6 object raise, 7 gaze heatmap on/off).
4. Unity laptop: see `unity/README.md`.
5. Self-tests (no camera): `python engine/selftest.py` and `python engine/selftest_phase4.py`.

## Demo script (Scenario 1, start to end, shows hand gestures AND object detection)
1. **Login (Bluetooth + face):** walk up with your iPhone. The app shows "Is this you, Marc?" and
   "Face matches" → logged in with no gesture. (Show a mismatch: a teammate's face → amber, needs thumbs up.)
2. **Profile (CRUD Read):** a returning user skips setup: "Welcome back · 2 sets today · last: squat".
   A new user does setup (height and weight by pointing) → CRUD Create + Update.
3. **Pick (hand gestures):** point at the ◀ ▶ arrows with your hand, thumbs up to start.
4. **Emotion:** smile at the phone → green "Feeling strong? Try +2.5 kg". Look sad → blue message, rest +30 s.
5. **Gaze:** look around the pick screen → the dashed box follows where you look most; key 7 shows
   the heatmap. Next session the controls move up if you looked mostly at the top.
6. **Set:** do curls with the bottle. Reps counted (skeleton $1 verdict) and the AR coach + dumbbell
   repeat each rep on the second laptop; the object's own path is classified ($1, source "object").
7. **Object input:** on the review screen, raise the bottle and hold it still → acts as a thumbs up.
8. **End + Delete (CRUD Delete):** end the workout; thumbs down twice deletes the profile.

## User study (5 users, for the ANOVA)
Terminal 2: `python engine/study.py`. Per user: `user 1`, `tech gesture` (users 1, 3, 5 first) or
`tech object` (users 2, 4 first), then `go confirm`, `go pick`, `go start`, `go end`, each followed by
`rate N` (ask the user 1–5). Then switch technique and repeat. `tech both` at the end.
Analyse: `python Paper/experiments/anova.py Paper/experiments/trials.csv`.

## Known limits (say so if asked)
- Gaze is iris-based and self-calibrating: good for a 3 × 4 grid at ~1 m, not for pixels.
- DeepFace and face_recognition are slow; they run about once a second, near screens only.
- The object "dumbbell" is a bottle unless a custom YOLO model is trained.
- Voice recognition is still simulated (keys on the remote), as in Phase II.
