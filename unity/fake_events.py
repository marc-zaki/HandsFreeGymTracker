"""fake_events.py  (Androws, Phase IV - Unity AR)

A fake hub for testing the Unity scene WITHOUT the Mac / camera / engine.

It pretends to be engine/hub.py: it listens on TCP port 9000, waits for
Unity's hello line {"kind":"hello","role":"unity"}, and then sends
newline-delimited JSON events in the same shape as the real hub:

    {"kind":"event","event":{"type":"rep","move":"curl","score":0.87}}

What it sends:
  * every 0.1 s : a "hand" event moving in a slow figure-8 (so the dumbbell
                  and the hand marker move across the image target)
  * every 2 s   : a "rep" (the coach repeats it), and 1 s later a "gesture" (it waves)
  * now and then: profile:loaded, face:id, move, emotion, action, object, fault
                  so every line of the rep board gets filled
  * every 10 s  : {"kind":"screen","id":"04","exercise":...} (a new set), like the
                  phone's screen messages that the hub sends to every part.

All values are made up for testing (they are NOT measurements).

Usage:
    python fake_events.py                 # port 9000, runs until Ctrl+C
    python fake_events.py --port 9001
    python fake_events.py --verbose       # print every event sent
Then in Unity set HubClient.hubIp = 127.0.0.1 (same laptop) and press Play.
Only the Python standard library is used.
"""

import argparse
import json
import math
import socket
import threading
import time

MOVES = ["curl", "squat", "press"]                  # exercises the coach can show
GESTURES = ["thumbsUp", "palm", "point"]             # names from app/src/events.ts
SHAPES = ["Open_Palm", "Closed_Fist", None]          # MediaPipe labels pose.py sends (or null)
EMOTIONS = ["happy", "neutral", "surprise", "sad"]
FAULTS = ["knees caving", "elbow drifting", "back arching"]


def make_event(event_type, **fields):
    """Wrap one event in the hub's message shape and return it as one JSON line."""
    event = {"type": event_type}
    event.update(fields)
    return json.dumps({"kind": "event", "event": event}) + "\n"


def make_screen(screen_id, exercise):
    """The phone's screen message, which the hub sends to every part (see vite.config.ts)."""
    return json.dumps({"kind": "screen", "id": screen_id, "exercise": exercise}) + "\n"


def event_script(step):
    """Return the list of lines to send at time step `step` (one step = 0.1 s).

    Kept as a pure function (no sockets) so test_fake_events.py can check it.
    """
    lines = []
    t = step * 0.1

    # Hand: a figure-8 around the middle of the camera image (0..1 coordinates).
    # For 1 s out of every 6 s, YOLO's object is the cursor instead (shape "object").
    x = 0.5 + 0.3 * math.sin(t * 0.8)
    y = 0.5 + 0.2 * math.sin(t * 1.6)
    object_time = int(t) % 6 == 3
    shape = "object" if object_time else SHAPES[(int(t) // 2) % len(SHAPES)]
    lines.append(make_event("hand", x=round(x, 3), y=round(y, 3), shape=shape))

    # Every 2 s (every 20 steps) one exercise "set" step.
    if step % 20 == 0:
        k = step // 20                       # how many 2-second ticks so far
        move = MOVES[(k // 5) % len(MOVES)]  # change exercise every 5 reps

        if k == 0:
            lines.append(make_event("profile:loaded", name="TestUser", height=175, weight=70,
                                    returning=True, lastScreen="02", lastExercise="curl",
                                    setsToday=0, totalSets=3, totalReps=30,
                                    heatmap={"02": [0] * 12}))
            lines.append(make_event("face:id", name="TestUser", confidence=0.9))
        if k % 5 == 0:   # a new set: pick screen, then the live set screen
            lines.append(make_screen("02", move))
            lines.append(make_screen("04", move))
        if k % 5 == 3:   # "move" = reps of a different exercise than the picked one
            lines.append(make_event("move", exercise=MOVES[(MOVES.index(move) + 1) % len(MOVES)]))
        if k % 3 == 0:
            lines.append(make_event("emotion", label=EMOTIONS[(k // 3) % len(EMOTIONS)], score=0.8))

        lines.append(make_event("rep", move=move, score=0.8))

        if k % 4 == 2:
            lines.append(make_event("action", source="object", move=move, score=0.75))
        if k % 7 == 6:
            lines.append(make_event("fault", kind=FAULTS[k % len(FAULTS)]))

    # A hand gesture 1 s after each rep, so the board shows the rep first, then the gesture.
    if step % 20 == 10:
        lines.append(make_event("gesture", g=GESTURES[(step // 20) % len(GESTURES)]))

    # During the object second, YOLO also reports the box (centre x, y in 0..1).
    if object_time:
        lines.append(make_event("object", label="bottle", x=round(x, 3), y=round(y, 3),
                                w=0.1, h=0.2, id=1))
    return lines


def serve_client(conn, addr, verbose, stop):
    """One thread per connected client, like the real hub."""
    try:
        # 1) The first line must be the hello.
        reader = conn.makefile("r", encoding="utf-8")
        hello_line = reader.readline()
        try:
            hello = json.loads(hello_line)
        except json.JSONDecodeError:
            print(f"[fake hub] {addr}: first line was not JSON: {hello_line!r}")
            return
        role = hello.get("role", "?")
        print(f"[fake hub] {addr} connected, role={role}")
        if hello.get("kind") != "hello" or role != "unity":
            print("[fake hub] warning: expected {'kind':'hello','role':'unity'}")

        # 2) Send the scripted events forever (until the client leaves).
        step = 0
        while not stop.is_set():
            for line in event_script(step):
                conn.sendall(line.encode("utf-8"))
                if verbose and '"hand"' not in line:
                    print("[fake hub] ->", line.strip())
            step += 1
            time.sleep(0.1)
    except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError):
        pass
    finally:
        print(f"[fake hub] {addr} disconnected")
        conn.close()


def run_server(port, verbose=False, stop=None, ready=None):
    """Listen on 0.0.0.0:port and start a thread for every client."""
    stop = stop or threading.Event()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen()
    srv.settimeout(0.5)                      # so Ctrl+C / stop is noticed quickly
    print(f"[fake hub] listening on port {port} (Unity: hubIp = 127.0.0.1 on this laptop)")
    if ready is not None:
        ready.set()
    try:
        while not stop.is_set():
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            threading.Thread(target=serve_client, args=(conn, addr, verbose, stop),
                             daemon=True).start()
    finally:
        srv.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Fake hub that sends gym events to Unity.")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--verbose", action="store_true", help="print every non-hand event sent")
    args = ap.parse_args()
    try:
        run_server(args.port, args.verbose)
    except KeyboardInterrupt:
        print("\n[fake hub] stopped")
