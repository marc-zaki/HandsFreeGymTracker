"""test_fake_events.py  (Androws, Phase IV - Unity AR)

No-Unity, no-camera test. It starts fake_events.py's server on a spare port,
connects to it exactly like HubClient.cs does (TCP, hello line, read lines),
and checks that the messages have the format Unity expects.

Run:  python unity/test_fake_events.py      (prints OK lines, exits 1 on failure)
"""

import json
import os
import re
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_events  # noqa: E402

# The event types GymMirror.cs reacts to (CONTEXT.md section 3).
KNOWN = {"rep", "gesture", "hand", "object", "action", "emotion",
         "face:id", "profile:loaded", "move", "fault"}


def check(cond, msg):
    if not cond:
        print("FAIL:", msg)
        sys.exit(1)
    print("OK  ", msg)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def contract_gestures():
    """The gesture names in app/src/events.ts (the team's contract), if the app is next to us."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "src", "events.ts")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        match = re.search(r"export type Gesture = (.*)", f.read())
    return set(re.findall(r"'(\w+)'", match.group(1))) if match else None


def test_script_is_pure():
    """event_script() alone: right shapes, no sockets involved."""
    lines = [line for step in range(0, 151) for line in fake_events.event_script(step)]
    messages = [json.loads(line) for line in lines]
    events = [m["event"] for m in messages if m["kind"] == "event"]
    screens = [m for m in messages if m["kind"] == "screen"]
    types = {e["type"] for e in events}
    check(all(line.endswith("\n") for line in lines), "every message ends with a newline")
    check({m["kind"] for m in messages} == {"event", "screen"}, "messages are events or screens")
    check(all(s["id"] and s["exercise"] in fake_events.MOVES for s in screens),
          "screen messages carry an id and the picked exercise")
    check(types <= KNOWN, f"only agreed event types are sent: {sorted(types)}")
    check(KNOWN <= types, "every event type GymMirror handles appears within 15 s")
    allowed = contract_gestures()
    if allowed is None:
        print("SKIP gesture names (app/src/events.ts not found)")
    else:
        sent = {e["g"] for e in events if e["type"] == "gesture"}
        check(sent <= allowed, f"gesture names {sorted(sent)} are in events.ts")
    hands = [e for e in events if e["type"] == "hand"]
    check(all(0 <= e["x"] <= 1 and 0 <= e["y"] <= 1 for e in hands), "hand x, y stay in 0..1")
    check(len({e["x"] for e in hands}) > 10, "the hand actually moves")


def test_over_tcp():
    """Connect like HubClient.cs and read ~2.5 s of messages."""
    port = free_port()
    stop, ready = threading.Event(), threading.Event()
    threading.Thread(target=fake_events.run_server, args=(port, False, stop, ready),
                     daemon=True).start()
    check(ready.wait(3), "fake hub starts listening")

    sock = socket.create_connection(("127.0.0.1", port), timeout=3)
    sock.sendall(b'{"kind":"hello","role":"unity"}\n')       # same bytes as HubClient.cs
    reader = sock.makefile("r", encoding="utf-8")

    got, end = [], time.time() + 2.5
    while time.time() < end:
        line = reader.readline()
        if not line:
            break
        got.append(json.loads(line))                        # every line must be valid JSON
    sock.close()
    stop.set()

    types = [m["event"]["type"] for m in got if m["kind"] == "event"]
    check(len(got) > 20, f"received {len(got)} messages in 2.5 s")
    check(all(m["kind"] in ("event", "screen") for m in got), 'every message is an "event" or "screen"')
    check(types.count("rep") >= 2, "at least 2 reps in 2.5 s (one every 2 s)")
    check("gesture" in types, "gesture events arrive")
    check(types.count("hand") >= 15, "hand events arrive about 10 per second")
    rep = next(m["event"] for m in got if m["kind"] == "event" and m["event"]["type"] == "rep")
    check(rep["move"] in fake_events.MOVES and "score" in rep, f"rep has move and score: {rep}")


if __name__ == "__main__":
    test_script_is_pure()
    test_over_tcp()
    print("ALL GREEN")
