"""Phase IV self-test, no camera or models needed: object input ($1 strokes, raise/side gestures),
the profile store (CRUD + progress), gaze mapping, and the hub routing every new part relies on.

  ~/.conda/envs/HCI_Project/bin/python engine/selftest_phase4.py
"""

import json
import math
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ok = True


def check(label, got, want):
    global ok
    good = got == want
    ok &= good
    print(("ok   " if good else "FAIL ") + f"{label}: {got}" + ("" if good else f"   (want {want})"))


# ---------------- object input (vision.py) ----------------
from vision import ObjectInput, ObjectMoves
import vision

FPS = 12


def run(path, seconds_still=0.6):
    """path: list of (x, y) per frame, then held still. Returns gestures and strokes."""
    inp, g, s = ObjectInput(), [], []
    t = 1000.0
    pts = [path[0]] * 6 + path + [path[-1]] * int(seconds_still * FPS)
    for x, y in pts:
        t += 1 / FPS
        ge, st = inp.update(t, x, y)
        if ge:
            g.append(ge)
        if st:
            s.append(st)
    return g, s


line = lambda a, b, n: [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
print("== object input")
check("raise the object (0.7 -> 0.4 in 0.5 s, hold): confirm", run(line((0.5, 0.7), (0.5, 0.4), 6))[0], ["thumbsUp"])
check("raise without holding still: nothing yet", run(line((0.5, 0.7), (0.5, 0.4), 6), seconds_still=0.1)[0], [])
check("small jitter: no gesture", run([(0.5 + 0.005 * math.sin(k), 0.6) for k in range(40)])[0], [])
check("slow drift up over 4 s: no gesture", run(line((0.5, 0.7), (0.5, 0.4), 48))[0], [])
check("quick move right in the image: swipeL", run(line((0.3, 0.5), (0.65, 0.5), 6))[0], ["swipeL"])
check("quick move left in the image: swipeR", run(line((0.7, 0.5), (0.35, 0.5), 6))[0], ["swipeR"])
check("one movement = one stroke", len(run(line((0.5, 0.7), (0.5, 0.4), 6))[1]), 1)

print("== $1 on object strokes (curl = up and back down, press = straight up, side raise = sideways)")
vision.TEMPLATES = Path(tempfile.mkdtemp())
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    moves = ObjectMoves()
    shapes = {
        "curl": lambda s: [(0.5 + 0.08 * math.sin(math.pi * k / 20) * s, 0.75 - 0.3 * math.sin(math.pi * k / 20) * s) for k in range(21)],
        "press": lambda s: [(0.5, 0.5 - 0.35 * s * k / 20) for k in range(21)],
        "side": lambda s: [(0.5 + 0.35 * s * k / 20, 0.6) for k in range(21)],
    }
    for name, f in shapes.items():
        for s in (0.9, 1.0, 1.1):
            moves.save(name, f(s))
for name, f in shapes.items():
    check(f"{name:5s} recognised as", moves.classify(f(0.95))[0], name)

# ---------------- profiles ----------------
print("== profile store (CRUD + progress)")
import profiles
profiles.STORE = Path(tempfile.mkdtemp())
check("read before create: none", profiles.read("Youssef"), None)
p = profiles.create("Youssef")
check("create", profiles.read("Youssef")["name"], "Youssef")
profiles.update("Youssef", height=178, weight=74.5)
profiles.update("Youssef", set={"exercise": "squat", "reps": ["ok"] * 10, "form": 86})
profiles.update("Youssef", screen="05")
profiles.update("Youssef", heatmap={"02": [0] * 11 + [5]})
profiles.update("Youssef", heatmap={"02": [0] * 11 + [3]})
s = profiles.summary(profiles.read("Youssef"))
check("update: height, weight kept", (s["height"], s["weight"]), (178, 74.5))
check("progress: resumes at last screen and exercise", (s["lastScreen"], s["lastExercise"], s["setsToday"]), ("05", "squat", 1))
check("heatmap accumulates across sessions", s["heatmap"]["02"][11], 8)
check("returning user", s["returning"], True)
check("delete", (profiles.delete("Youssef"), profiles.read("Youssef")), (True, None))

# ---------------- gaze ----------------
print("== gaze mapping")
from gaze import Calibrator, cell_of, eye_ratios
check("cells: top-left 0, bottom-right 11", (cell_of(0, 0), cell_of(0.99, 0.99), cell_of(0.5, 0.5)), (0, 11, 7))
cal = Calibrator()
for k in range(60):
    cal.map(0.3 + 0.4 * (k % 10) / 9, 0.3 + 0.4 * (k % 7) / 6)
x, y = cal.map(0.7, 0.3)
check("calibrated: extreme right/top maps near (1, 0)", (round(x, 1), round(y, 1)), (1.0, 0.0))
class L:
    def __init__(s, x, y): s.x, s.y = x, y
lm = [L(0.5, 0.5)] * 478
for (o, i, u, d, c), (ox, ix) in zip(((33, 133, 159, 145, 468), (263, 362, 386, 374, 473)), ((0.30, 0.40), (0.70, 0.60))):
    lm = list(lm)
    lm[o], lm[i], lm[u], lm[d] = L(ox, 0.5), L(ix, 0.5), L((ox + ix) / 2, 0.48), L((ox + ix) / 2, 0.52)
    lm[c] = L((ox + ix) / 2, 0.5)
check("iris centred in both eyes -> (0.5, 0.5)", tuple(round(v, 2) for v in eye_ratios(lm)), (0.5, 0.5))

# ---------------- hub routing ----------------
print("== hub routing (frames to every camera part, events to phone + listeners, mode to all)")
import hub
hub.PORT = 9123
hub.print = lambda *a, **k: None
threading.Thread(target=hub.main, daemon=True).start()
time.sleep(0.4)


def client(role):
    s = socket.create_connection(("127.0.0.1", 9123))
    s.sendall((json.dumps({"kind": "hello", "role": role}) + "\n").encode())
    s.settimeout(0.5)
    return s


def got(s):
    buf = b""
    try:
        while True:
            buf += s.recv(1 << 20)
    except socket.timeout:
        pass
    return [json.loads(l) for l in buf.split(b"\n") if l]


roles = ["bridge", "pose", "vision", "face", "gaze", "unity", "profiles", "study", "bluetooth"]
c = {r: client(r) for r in roles}
time.sleep(0.3)
c["bridge"].sendall(b'{"kind":"frame","jpg":""}\n')
c["face"].sendall(b'{"kind":"event","event":{"type":"emotion","label":"happy"}}\n')
c["study"].sendall(b'{"kind":"mode","technique":"object"}\n')
c["bridge"].sendall(b'{"kind":"profile","op":"login","name":"Marc"}\n')
time.sleep(0.4)
rx = {r: [m["kind"] for m in got(s)] for r, s in c.items()}
check("frame reaches pose, vision, face, gaze only", sorted(r for r in roles if "frame" in rx[r]), ["face", "gaze", "pose", "vision"])
check("event reaches phone, unity, profiles, study", sorted(r for r in roles if "event" in rx[r]), ["bridge", "profiles", "study", "unity"])
check("mode reaches every part but its sender", sorted(r for r in roles if "mode" in rx[r]), sorted(r for r in roles if r != "study"))
check("profile message reaches the profile store only", [r for r in roles if "profile" in rx[r]], ["profiles"])

print("\nALL GOOD" if ok else "\nFAILURES ABOVE")
sys.exit(0 if ok else 1)
