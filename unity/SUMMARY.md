# Phase IV, Unity AR objects (Androws): work summary

Rubric item: **Display AR objects (2 marks).** Branch: `androws-phase4`. Everything is inside `unity/`;
no other team member's files were changed and the event format is unchanged.

## What was built

A Unity project (Unity 6.0 LTS + Vuforia Engine 11.4, Lab 9/10 style) that runs on its own laptop and
shows gym objects on a printed image target. They react live to events from the Mac's `engine/hub.py`.

| AR object | What it does | Driven by |
|---|---|---|
| Coach avatar | repeats each counted rep (curl, squat, press); waves on a hand gesture; head colour shows mood | `rep`, `action`, `gesture`, `emotion` |
| Dumbbell | follows the user's hand (or the YOLO-tracked object) across the target; lifts on reps | `hand`, `object`, `rep` |
| Rep board (3D text) | name, exercise, reps, last action, mood, what is tracked, form fault | `profile:loaded`, `face:id`, `screen`, `rep`, `action`, `move`, `emotion`, `fault` |
| Hand marker | sits where the hand is; colour = hand shape (orange = object cursor); pulses on a gesture | `hand`, `gesture` |

The coach and dumbbell copy the user's hand actions, which covers the TA's note "an object that does the
same actions as the user's hands". With the engine off, the board says *Waiting for the engine...*.

## Files

| File | Purpose |
|---|---|
| `Assets/Scripts/HubClient.cs` | TCP client: sends `{"kind":"hello","role":"unity"}`; reads lines on a background thread into a `ConcurrentQueue`; parses at most 100 per frame with `JsonUtility` in `Update()`; retries every 2 s; static `OnEvent`, `OnScreen` and `Connected` |
| `Assets/Scripts/GymMirror.cs` | sits on the Image Target, builds the 4 objects from primitives and animates them with a timer + `Mathf.Sin` (no Animator); flips hand x (AR view is a mirror) |
| `Assets/Scripts/GymEvent.cs` | `[Serializable]` data classes for the JSON messages |
| `Assets/Scenes/GymAR.unity` | the AR scene: AR Camera, Image Target (GymTracker / gym_target, GymMirror, Stage Size 0.2), Hub |
| `Assets/Scenes/GymTest.unity` + `Assets/Editor/GymARSetup.cs` | same objects without Vuforia, for quick tests; menu *Gym AR* rebuilds it and sets VS 2019 |
| `Assets/StreamingAssets/Vuforia/GymTracker.*` | the Device database from Vuforia Target Manager |
| `target/gym_target.png`, `target/make_target.py` | the image target (print at 20 x 20 cm) and the script that draws it; Vuforia rated it **5/5 stars** |
| `fake_events.py`, `test_fake_events.py` | fake hub (no Mac needed) and its no-camera test |
| `README.md` | setup (Unity, Vuforia, license, database, scene), testing, discussion-day steps, answers to the TA questions |

## Version change: Unity 6 instead of the lab's 2021.3

Vuforia now only offers Engine **11.4**, which needs **Unity 6 (6000.0.38+)**. The 10.x versions for
2021.3 are no longer downloadable from developer.vuforia.com or the Asset Store. So the project was upgraded
to **Unity 6.0.85f2**. The scripts compiled with no changes.

## Testing (2026-12-18)

| Check | Result |
|---|---|
| `python unity/test_fake_events.py` (no Unity, no camera) | **ALL GREEN**: only agreed event types; gesture names match `app/src/events.ts`; hand x,y in 0..1; real TCP hello and messages |
| `python engine/selftest_hub.py` (team's hub test) | **ALL GOOD**, including "event from pose goes to ... unity" |
| Unity 6 compile | 0 errors (batch mode and editor console) |
| `GymTest` scene + fake hub, Unity 2021.3 and again on Unity 6 | connects; board fills; coach repeats reps and waves; dumbbell and marker move; engine off shows *Waiting...*; reconnects by itself |
| `GymAR` scene, Play with the webcam | Vuforia 11.4 starts with the license, loads the GymTracker dataset, webcam video shows, Hub connected to the fake hub, 0 errors |
| Image target seen by the webcam (gym_target.png on a phone) | **works**: log `gym_target TRACKED -- NORMAL`; coach (doing curls), dumbbell and rep board drawn on the target and moving with the fake hub |
| Fixes found in that test | the rep board was mirrored/upside down, so it now turns to face the camera (board read "TestUser, curl, Reps 2, palm, neutral"); objects floated off when Vuforia lost the image (`EXTENDED_TRACKED`), so the Image Target now shows them only while **Tracked** (re-tested: lost image = no objects) |

`python engine/selftest.py` and `npx tsc --noEmit` were not run on this laptop (no mediapipe / npm here);
no engine or app files were changed.

## Kept out of git (on purpose)

- Vuforia license key (`Assets/Resources/VuforiaConfiguration.asset`, git-ignored). Checked: the key is in no committed file.
- `Packages/com.ptc.vuforia.engine-11.4.4.tgz` (132 MB, over GitHub's limit). README explains how to get it.
- `Library/`, `Temp/`, `obj/`, `.vs/`, `*.csproj`, `*.sln`, and Vuforia's local cache `QCAR/`.

## Discussion day

1. Both laptops on the same Wi-Fi (not an isolating guest network).
2. Mac: `sh engine/start.sh`; the hub prints the IP to use.
3. Unity laptop: open `GymAR`, select **Hub**, set **Hub Ip** to that IP, press **Play**, show the printed target
   about 30 cm from the camera, top edge tilted back about 45° (phone: half brightness).
