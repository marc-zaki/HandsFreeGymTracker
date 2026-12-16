# AR app (Unity + Vuforia), second laptop

Shows several gym objects on a printed image target (a coach avatar, a dumbbell, a rep board, a hand
marker) that copy the user live from the engine: reps, gestures, the hand / object position, $1
actions, mood and name. Follows Lab 9 (Unity) and Lab 10 (Vuforia).

## Set up (once)
1. Unity Hub → new **3D** project (the lab used 2021.3). Import the Vuforia Engine package and add your
   license key (Lab 10: Vuforia developer portal → Plan & license → Basic).
2. Target Manager → add a database → add an image target (any detailed picture; print it) → download
   the database for Unity and import it.
3. Scene: delete everything except the light. GameObject → Vuforia Engine → **AR Camera**, then
   **Image Target** (Type: From Database, pick your target).
4. Copy `Assets/Scripts/HubClient.cs` and `GymMirror.cs` into the project's `Assets/Scripts/`.
5. Create an empty GameObject "Hub", add **HubClient**, and set **host** to the Mac's Wi-Fi IP (the
   hub prints it when it starts: `hub listening on port 9000 (Unity connects to this Mac's Wi-Fi IP: …)`).
6. Add **GymMirror** to the **Image Target**. Leave the fields empty to get the built-in primitive
   models, or drag in your own: the Lab 10 model as *Coach*, its arm as *Coach Arm*, a dumbbell model.

## Run (discussion day)
1. Both laptops on the same Wi-Fi. On the Mac start the engine (`sh engine/start.sh`). macOS may ask
   whether Python can accept incoming connections: **Allow**.
2. Press Play in Unity and point the laptop camera at the printed target. The rep board says
   "Waiting for the engine…" in red until it connects, then turns white.
3. Do a rep: the coach and the dumbbell repeat it. Move your hand near the phone: the dumbbell follows.

If it never connects: check the IP, that both laptops are on the same network (not a guest network
that isolates devices), and that the Mac's firewall allows Python.
