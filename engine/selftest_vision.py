"""Self-test for engine/vision.py with synthetic object paths (no camera, no YOLO needed).

Checks:
  1. Quick raise + hold still confirms ("thumbsUp")
  2. Raise without holding still does not confirm
  3. Jitter does not trigger any gesture
  4. Slow upward or sideways drift does not trigger any gesture
  5. Quick sideways flick triggers swipeL / swipeR
  6. Two objects in view -> picks the biggest box
  7. $1 (DollarPy) recognises three object action shapes (curl, press, sideways) after
     recording a few synthetic templates each.

Run:
  ~/.conda/envs/HCI_Project/bin/python engine/selftest_vision.py
"""

import math
import sys
import tempfile
from pathlib import Path

import vision

FPS = 12
DT = 1.0 / FPS


def run_gestures(points: list[tuple[float, float]], dt: float = DT) -> list[str]:
    """Feed a synthetic sequence of (x, y) positions into ObjectGestures and collect fired gestures."""
    g = vision.ObjectGestures()
    t = 100.0
    fired = []
    for pos in points:
        res = g.update(pos, t)
        if res:
            fired.append(res)
        t += dt
    return fired


def lerp_path(p0: tuple[float, float], p1: tuple[float, float], n: int) -> list[tuple[float, float]]:
    return [
        (p0[0] + (p1[0] - p0[0]) * i / max(n - 1, 1), p0[1] + (p1[1] - p0[1]) * i / max(n - 1, 1))
        for i in range(n)
    ]


def make_curl(scale: float = 1.0, ox: float = 0.5, oy: float = 0.6) -> list[tuple[float, float]]:
    """Curved arc going up and to the right, like a bicep curl viewed slightly from the side."""
    pts = []
    for i in range(18):
        theta = math.pi * (i / 17)  # 0 -> pi
        x = ox + 0.14 * scale * math.sin(theta)
        y = oy - 0.24 * scale * (1 - math.cos(theta)) / 2
        pts.append((x, y))
    return pts


def make_press(scale: float = 1.0, ox: float = 0.5, oy: float = 0.7) -> list[tuple[float, float]]:
    """Straight vertical movement up and back down (overhead press)."""
    up = lerp_path((ox, oy), (ox, oy - 0.32 * scale), 10)
    down = lerp_path((ox, oy - 0.32 * scale), (ox, oy), 10)
    return up + down[1:]


def make_sideways(scale: float = 1.0, ox: float = 0.3, oy: float = 0.5) -> list[tuple[float, float]]:
    """Straight horizontal movement left to right."""
    return lerp_path((ox, oy), (ox + 0.38 * scale, oy), 14)


def run_stroke(actions: vision.ObjectActions, path: list[tuple[float, float]], t0: float = 100.0):
    """Wrap a path with still frames before and after so ObjectActions segments one stroke."""
    seq = [path[0]] * 6 + path + [path[-1]] * 8
    t = t0
    strokes = []
    for pos in seq:
        st = actions.update(pos, t)
        if st is not None:
            strokes.append(st)
        t += DT
    return strokes


ok = True


def check(label: str, got, want) -> None:
    global ok
    good = got == want
    ok &= good
    print(("ok   " if good else "FAIL ") + f"{label}: {got}" + ("" if good else f"   (want {want})"))


print("== ObjectGestures: raise + hold confirms")
raise_hold = (
    [(0.5, 0.72)] * 4
    + lerp_path((0.5, 0.72), (0.5, 0.45), 5)  # quick raise (~0.42 s)
    + [(0.5 + (0.004 if i % 2 else -0.004), 0.45) for i in range(10)]  # hold still (~0.83 s)
)
check("quick raise + hold -> thumbsUp", run_gestures(raise_hold), ["thumbsUp"])

raise_no_hold = (
    [(0.5, 0.72)] * 4
    + lerp_path((0.5, 0.72), (0.5, 0.45), 5)
    + lerp_path((0.5, 0.45), (0.5, 0.72), 5)  # drops immediately without holding
    + [(0.5, 0.72)] * 8
)
check("raise without hold -> nothing", run_gestures(raise_no_hold), [])

print("== ObjectGestures: jitter and slow drift do not trigger")
jitter = [
    (0.5 + 0.018 * math.sin(i * 1.7), 0.5 + 0.018 * math.cos(i * 2.3))
    for i in range(60)
]
check("jitter (5 s) -> nothing", run_gestures(jitter), [])

slow_up = lerp_path((0.5, 0.85), (0.5, 0.20), 72) + [(0.5, 0.20)] * 12  # 6 s slow drift up
check("slow upward drift -> nothing", run_gestures(slow_up), [])

slow_side = lerp_path((0.15, 0.5), (0.85, 0.5), 72)  # 6 s slow drift sideways
check("slow sideways drift -> nothing", run_gestures(slow_side), [])

print("== ObjectGestures: sideways flicks swipe")
flick_pos_x = [(0.30, 0.5)] * 4 + lerp_path((0.30, 0.5), (0.65, 0.5), 5) + [(0.65, 0.5)] * 4
check("quick flick +x -> swipeL (unmirrored front camera)", run_gestures(flick_pos_x), ["swipeL"])

flick_neg_x = [(0.65, 0.5)] * 4 + lerp_path((0.65, 0.5), (0.30, 0.5), 5) + [(0.30, 0.5)] * 4
check("quick flick -x -> swipeR (unmirrored front camera)", run_gestures(flick_neg_x), ["swipeR"])

print("== Two bottles in view: biggest box wins")
picked = vision.pick_biggest_box([
    {"label": "bottle", "x": 0.2, "y": 0.5, "w": 0.08, "h": 0.15, "id": 1},
    {"label": "bottle", "x": 0.6, "y": 0.5, "w": 0.16, "h": 0.30, "id": 2},
])
check("biggest box track id", picked["id"] if picked else None, 2)

print("== $1 ObjectActions: record 3 templates each (curl, press, sideways), then recognise")
tmp_dir = Path(tempfile.mkdtemp())
actions = vision.ObjectActions(templates_dir=tmp_dir)
SHAPES = {"curl": make_curl, "press": make_press, "sideways": make_sideways}

t_cursor = 100.0
for name, fn in SHAPES.items():
    for scale, ox in ((0.9, 0.45), (1.0, 0.50), (1.1, 0.55)):
        strokes = run_stroke(actions, fn(scale=scale, ox=ox), t0=t_cursor)
        t_cursor += 10.0
        assert len(strokes) == 1, f"expected 1 stroke while recording {name}, got {len(strokes)}"
        actions.save(name, strokes[0])

for name, fn in SHAPES.items():
    strokes = run_stroke(actions, fn(scale=0.95, ox=0.48), t0=t_cursor)
    t_cursor += 10.0
    verdict = actions.classify(strokes[0])[0] if strokes else None
    check(f"recognise {name:8s}", verdict, name)

print("\nALL GOOD" if ok else "\nFAILURES ABOVE")
sys.exit(0 if ok else 1)
