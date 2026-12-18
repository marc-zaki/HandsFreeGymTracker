"""Self-test for engine/face.py with synthetic 128-d encodings (no camera, no models needed).

Checks:
  1. Known face within tolerance matches the right person
  2. Multiple enrolled people -> closest distance wins
  3. Unknown face outside tolerance returns "unknown"
  4. Threshold boundary (0.49 matches, 0.51 is unknown at tolerance=0.5)
  5. Empty enrolled list returns ("unknown", 0.0)
  6. Two faces in view -> biggest bounding box wins (empty -> None)
  7. Screen sets: ID runs on login (00) only; emotion skips far workout screens

Run:
  python engine/selftest_face.py
"""

import sys

import face

ok = True


def check(label: str, got, want) -> None:
    global ok
    good = got == want
    ok &= good
    print(("ok   " if good else "FAIL ") + f"{label}: {got}" + ("" if good else f"   (want {want})"))


def vec(d0: float, d1: float = 0.0) -> list[float]:
    """Synthetic 128-d face encoding vector."""
    return [d0, d1] + [0.0] * 126


print("== Face matching with synthetic 128-d encodings")
check(
    "known face inside tolerance (dist 0.20 <= 0.50)",
    face.match_encoding(vec(0.20), ["Shahd"], [vec(0.0)], tolerance=0.5),
    ("Shahd", 0.8),
)

team_names = ["Marc", "Shahd", "Susanna"]
team_encs = [vec(0.0, 0.0), vec(1.0, 0.0), vec(2.0, 0.0)]
check(
    "multiple enrolled -> closest face wins",
    face.match_encoding(vec(0.85, 0.0), team_names, team_encs, tolerance=0.5),
    ("Shahd", 0.85),
)

check(
    "unknown face outside tolerance (dist 0.80 > 0.50)",
    face.match_encoding(vec(5.0, 0.80), team_names, team_encs, tolerance=0.5),
    ("unknown", 0.0),
)

print("== Threshold boundary (tolerance = 0.50)")
check(
    "just inside boundary (dist 0.49)",
    face.match_encoding(vec(0.49), ["Shahd"], [vec(0.0)], tolerance=0.5)[0],
    "Shahd",
)
check(
    "just outside boundary (dist 0.51)",
    face.match_encoding(vec(0.51), ["Shahd"], [vec(0.0)], tolerance=0.5)[0],
    "unknown",
)

print("== Empty enrolled list")
check(
    "no enrolled faces -> unknown, 0.0",
    face.match_encoding(vec(0.10), [], [], tolerance=0.5),
    ("unknown", 0.0),
)

print("== Two faces in view: biggest bounding box wins")
# face_recognition format is (top, right, bottom, left)
small_far_face = (20, 140, 100, 60)       # 80 x 80 = 6,400 px^2
big_near_face = (40, 360, 280, 120)       # 240 x 240 = 57,600 px^2
check(
    "biggest face box wins",
    face.pick_biggest_face([small_far_face, big_near_face]),
    big_near_face,
)
check("no faces detected -> None", face.pick_biggest_face([]), None)

print("== Screen scope checks")
check("ID runs on login screen only", face.ID_SCREENS, {"00"})
check(
    "far workout screens excluded from DeepFace",
    all(s not in face.NEAR_SCREENS for s in ("03", "03b", "04", "05")),
    True,
)

print("\nALL GOOD" if ok else "\nFAILURES ABOVE")
sys.exit(0 if ok else 1)
