# Unity AR: gym objects on an image target (Androws, Phase IV)

Rubric item: **Display AR objects (2 marks).** Unity runs on its own laptop (not the Mac).
This `unity/` folder **is** the Unity project. The scene shows, on a printed image target:

| Object | What it does | Message(s) |
|---|---|---|
| **Coach** (primitives) | repeats each counted rep: squats down, curls or presses; waves when the user makes a hand gesture | `rep`, `action`, `gesture` |
| **Dumbbell** | follows the user's hand (or the YOLO-tracked object) across the target; lifts on curl/press reps | `hand`, `object`, `rep` |
| **Rep board** (3D text) | user name, exercise, rep count, last action, mood, what is tracked, form fault | `profile:loaded`, `face:id`, `screen`, `rep`, `action`, `move`, `emotion`, `fault` |
| **Hand marker** (disc) | sits where the hand is; white open palm, blue fist, orange when the object is the cursor, cyan otherwise; pulses on a gesture | `hand`, `gesture` |

The coach and the dumbbell doing what the user's hands do covers the TA's note "have an object
do the same actions as the hands". With no engine running, the board says *Waiting for the engine...*
and the coach just breathes.

## Files

```
unity/
  Assets/Scripts/GymEvent.cs    JSON data classes (one class for all event types + screen fields)
  Assets/Scripts/HubClient.cs   TCP client for engine/hub.py (background thread + queue)
  Assets/Scripts/GymMirror.cs   builds and animates the AR objects (goes on the Image Target)
  fake_events.py                fake hub: sends rep / gesture / hand / screen ... messages, no Mac needed
  test_fake_events.py           no-Unity test of the fake hub and the message format
  Assets/Scenes/GymAR.unity     the Vuforia scene: AR Camera + Image Target (GymMirror) + Hub
  Assets/Scenes/GymTest.unity   the same objects without Vuforia (plain camera, for quick tests)
  Assets/StreamingAssets/Vuforia/  the GymTracker image-target database (from Target Manager)
  target/gym_target.png         the image target to print (20 x 20 cm); make_target.py draws it
  target/GymTracker.unitypackage   the database as downloaded from Target Manager (already imported)
```

## How the data gets to Unity

```
Mac: pose.py, vision.py, face.py ... --> hub.py (TCP :9000) --newline JSON--> HubClient.cs --> GymMirror.cs
                                         (sends every event to role "unity")   (this laptop)
```

1. `HubClient` connects to `hubIp:9000` and sends `{"kind":"hello","role":"unity"}\n`.
   `hub.py` lists `unity` in `EVENT_LISTENERS`, so it then gets every event (`engine/selftest_hub.py` checks this).
2. A background thread reads one line per message and puts it in a `ConcurrentQueue`.
3. `Update()` takes at most 100 lines per frame and parses them with `JsonUtility` into `HubMessage`:
   - `{"kind":"event","event":{...}}` fires `HubClient.OnEvent(GymEvent)`;
   - `{"kind":"screen","id":"04","exercise":"curl"}` fires `HubClient.OnScreen(id, exercise)`.
4. If the connection drops (e.g. the hub restarted), it retries every 2 s by itself.

Meaning of the less obvious messages (from `app/src/events.ts`):
`move {exercise}` = the user is doing a **different** exercise than the one picked (shown as "wrong move");
`rep.move` can be `null` (then the picked exercise is used); `hand.shape` is a MediaPipe label
(`Open_Palm`, `Closed_Fist`, ...), `"object"` when YOLO's object is the cursor, or `null`;
`object.x, y` is the box **centre**, 0..1. Entering screen `04` (live set) resets the rep count, like the phone.

## Setup (once)

**Why Unity 6 and not the lab's 2021.3:** Vuforia now only offers **Vuforia Engine 11.4**, which needs
**Unity 6 (6000.0.38 or newer)**; the 10.x versions that ran on 2021.3 are no longer downloadable
(checked 2026-12-18 on developer.vuforia.com and the Asset Store). So this project is on
**Unity 6.0 LTS (6000.0.85f2)**, Built-in Render Pipeline. The scripts did not need any change.

1. **Unity**: Unity Hub > *Installs > Install Editor* > **Unity 6.0 LTS**. Then *Projects > Add >
   Add project from disk* and pick this `unity/` folder. `Library/` is rebuilt by Unity and ignored by git.
2. **Vuforia Engine 11.4** (not in git: the file is 132 MB, over GitHub's 100 MB limit). Get
   `com.ptc.vuforia.engine-11.4.4.tgz` and put it in `unity/Packages/`; `Packages/manifest.json` already
   points to it (`"com.ptc.vuforia.engine": "file:com.ptc.vuforia.engine-11.4.4.tgz"`).
   Where to get it: developer.vuforia.com > *Downloads > SDK > Download for Unity*
   (`add-vuforia-package-11-4-4.unitypackage`), or the free *Vuforia Engine* asset in the Asset Store.
   That package is a whole sample project: **do not import all of it** (it overwrites `ProjectSettings/`
   and `manifest.json`). Import only `Assets/Editor/Migration/com.ptc.vuforia.engine-11.4.4.tgz`, or
   copy that one file out of it into `Packages/`. The first time Unity starts Vuforia it shows the
   *Vuforia 11.4 Software License* dialog: read it and accept it yourself.
3. **License key**: developer.vuforia.com > *Plan & Licenses* > *Generate Basic License* (name `GymAR`),
   open it and copy the key. In Unity: select **ARCamera** > *Vuforia Behaviour* >
   **Open Vuforia Engine configuration** > paste into **App License Key**.
   The key is stored in `Assets/Resources/VuforiaConfiguration.asset`, which `.gitignore` keeps out of git.
   Never paste the key into a script or the README.
4. **Image target database** (already done, files are in git): Target Manager > Device database
   `GymTracker` > Single Image `target/gym_target.png`, width `0.2` (metres), name `gym_target`.
   Vuforia rated it **5 / 5 stars**. The downloaded `target/GymTracker.unitypackage` was imported, so the
   database is in `Assets/StreamingAssets/Vuforia/GymTracker.dat/.xml`. Print `target/gym_target.png`
   at **20 x 20 cm** (it is 2000 px at 254 dpi; print at 100 %, no "fit to page").
5. **Scene** `Assets/Scenes/GymAR.unity` (already in git; this is how it was built):
   - deleted *Main Camera*; *GameObject > Vuforia Engine > AR Camera*;
   - *GameObject > Vuforia Engine > Image Target*; *Image Target Behaviour*: *Type = From Database*,
     *Database = GymTracker*, *Image Target = gym_target*;
   - added **GymMirror** to the Image Target, **Stage Size = 0.2** (same as the target width). If the
     objects look too big or too small, change only this number;
   - *GameObject > Create Empty*, named `Hub`, added **HubClient**, **Hub Ip** (see below).
6. **Play Mode** is *Webcam* (Vuforia's default, `playModeType: 0`): press **Play**, hold the printout in
   front of the laptop camera. Vuforia's *DefaultObserverEventHandler* on the Image Target shows the
   objects only while the status is **Tracked** (set to *Tracked*, not *Tracked or Extended Tracked*: a
   laptop webcam has no motion sensor, so "extended" guesses drift and the objects would float away).

**Holding the target for the webcam** (tested 2026-12-18): about 30 cm from the camera, the whole image
visible in the Game view, top edge **tilted back about 45°** (the objects stand up out of the paper, so
straight-on you only see the coach's head). On a phone, use about **half brightness**: at full brightness
the camera sees a white screen and loses the image. The rep board always turns to face the camera
(`LateUpdate` in GymMirror), so it reads correctly however the target is held.

Optional own models: drag a prefab into GymMirror's **Dumbbell Prefab** (replaces the primitive dumbbell)
or **Extra Prefab** (e.g. the Lab 10 model; it jumps on every rep).

## Testing without the Mac

```
python unity/test_fake_events.py      # no Unity, no camera: checks the fake hub's messages (prints ALL GREEN)
python unity/fake_events.py --verbose # fake hub on port 9000
```

In Unity set **Hub Ip = 127.0.0.1**, press Play, show the target. Expected:
- the top-left label says *Hub: connected* and the event counter goes up;
- the board shows `TestUser`, the exercise, reps going up every 2 s (back to 0 every 10 s: a new set);
- the coach repeats each rep (curl, then squat, then press) and waves on each gesture;
- the dumbbell and the disc move across the target in a figure 8 (orange for 1 s every 6 s: object cursor).

Stop `fake_events.py` -> the board switches to *Waiting for the engine...*; start it again -> it
reconnects within about 2 s.

**Quick check without Vuforia or a printout:** open `Assets/Scenes/GymTest.unity` (camera, light, a
white square standing in for the printout, the `Hub`, and **GymMirror** on an empty "ImageTarget").
If it is missing, the **Gym AR > Create Test Scene (no Vuforia)** menu rebuilds it
(`Assets/Editor/GymARSetup.cs`, editor-only). Tested on 2026-12-18 with Unity 2021.3.45f2: connects,
board fills, reps/gestures/faults/mood animate, engine-off shows *Waiting...*, and it reconnects when the
fake hub starts. Re-checked after the move to Unity 6.0.85f2: 0 compile errors, connects, board fills,
coach and dumbbell animate.

**Script editor:** *Edit > Preferences > External Tools > External Script Editor = Visual Studio 2019*
(or **Gym AR > Use Visual Studio 2019**). VS 2019 needs the **Game development with Unity** workload
(Visual Studio Installer > Modify); `unity/.vsconfig` lists it. Then double-clicking a script opens the
`unity` solution in VS, and **Attach to Unity** debugs the running scene.

## Discussion day (real engine)

1. Both laptops on the **same Wi-Fi** (not a guest network that isolates devices; a phone hotspot works).
2. On the Mac: `sh engine/start.sh`; `hub.py` prints `Unity laptop: connect to <ip>:9000`.
   macOS may ask whether Python can accept incoming connections: **Allow**.
3. Type that IP into HubClient's **Hub Ip** (you can change it while in Play mode; the next retry uses it).
4. The label should say *connected* and the event counter should go up when you move your hand.

## Notes for the TA questions

- **Image target detection/tracking**: Vuforia extracts feature points (corners with high contrast) from
  the uploaded image into the device database; each camera frame is matched against those features to
  find the image and compute its 6-DoF pose, which moves the Image Target (and our child objects).
  Detail-rich, non-repetitive images give more features and better tracking (the star rating).
- **Why a background thread**: `ReadLine()` blocks until a message arrives; on the main thread Unity
  would freeze.
- **Why a queue**: Unity objects may only be touched from the main thread, so the reader thread only
  hands text to `Update()` through a thread-safe `ConcurrentQueue`. Max 100 per frame so a burst cannot
  stall a frame.
- **Unknown JSON fields**: `JsonUtility` ignores keys we did not declare (e.g. `heatmap`) and leaves
  missing fields at their default (null/0), so other teammates can add fields without breaking Unity.
- **Why flip x**: the engine's `hand.x` is in the raw (unmirrored) camera image; the user sees a mirror,
  so `x -> 1 - x` makes the dumbbell move to the side the user moves their hand. `flipX` toggles it.
- **Hub restart**: the read fails or returns null, `Connected` becomes false (board says waiting), the
  thread sleeps 2 s and reconnects and sends the hello again.
- **Avatar animation**: no Animator. `p = (now - start) / duration`, `s = sin(p * PI)` goes 0 -> 1 -> 0;
  squat scales the legs by `1 - 0.4 s` and lowers the upper body; curl rotates the arm pivot around x by
  `130 s` degrees; press rotates around z by `170 s` degrees.
