"""Self-test: synthetic 3D skeletons doing each exercise, run through the engine's own rep counting
and DollarPy classification, with no camera. Checks that every exercise counts, that the others do
not count it, that the form faults fire, and that DollarPy tells the four apart.

  ~/.conda/envs/HCI_Project/bin/python engine/selftest.py

It cannot prove the camera sees you well (lighting, distance, MediaPipe's own errors): use
`sh engine/start.sh --show --debug` for that. It proves the logic is right once it does.
"""

import math
import sys
import tempfile
import types
from pathlib import Path

import pose

ASPECT = 4 / 3  # portrait frame: height / width
FPS = 12
SH, HIPW, TORSO, THIGH, SHIN, UPPER, FORE = 0.20, 0.10, 0.50, 0.42, 0.42, 0.30, 0.27  # metres


class P:
    def __init__(self, x, y, z=0.0, v=1.0):
        self.x, self.y, self.z, self.visibility = x, y, z, v


def to_image(j, ox, oy):
    """Orthographic camera: 1 m = 0.45 of the frame width."""
    return P(0.5 + (j[0] + ox) * 0.45, 0.5 + (j[1] + oy) * 0.45 / ASPECT, j[2], j[3] if len(j) > 3 else 1.0)


def build(joints, ox=0.0, oy=0.0):
    """joints: {landmark index: (x, y, z[, visibility])} in metres, y down -> (image, world) lists."""
    lm, wl = [P(0.5, 0.5)] * 33, [P(0, 0, 0)] * 33
    for i, j in joints.items():
        lm[i] = to_image(j, ox, oy)
        wl[i] = P(*j[:3])
    return lm, wl


def standing(squat=0.0, curl=(0.0, 0.0), press=0.0, knee_in=False):
    """Facing the camera. squat 0..1 (to a 80 deg knee), curl: per-arm 0..1 (to 40 deg elbow), press 0..1."""
    a, g = math.radians(70 * squat), math.radians(30 * squat)
    j = {}
    for sgn, hip, kn, an, sh, el, wr, left in ((-1, pose.L_HIP, pose.L_KN, pose.L_AN, pose.L_SH, pose.L_EL, pose.L_WR, 0), (1, pose.R_HIP, pose.R_KN, pose.R_AN, pose.R_SH, pose.R_EL, pose.R_WR, 1)):
        ankle = (sgn * 0.18, 0.0, 0.0)
        kx = sgn * (0.20 * (1.1 - 0.5 * squat) if knee_in else 0.20 * 1.1)
        knee = (kx, -SHIN * math.cos(g), SHIN * math.sin(g))
        hipj = (sgn * HIPW, knee[1] - THIGH * math.cos(a), knee[2] - THIGH * math.sin(a))
        beta = a * 0.5
        shj = (sgn * SH, hipj[1] - TORSO * math.cos(beta), hipj[2] + TORSO * math.sin(beta))
        j[an], j[kn], j[hip], j[sh] = ankle, knee, hipj, shj
        # arms: hanging (curl: the forearm swings up and forward; press: racked to overhead)
        if press > 0 or "press_mode" in standing.__dict__:
            pass
        c = curl[left]
        if press:
            phi = math.radians(60 + 120 * press)
            elbow = (shj[0] + sgn * UPPER * math.sin(phi), shj[1] + UPPER * math.cos(phi), shj[2])
            wrist = (elbow[0], elbow[1] - FORE, elbow[2])
        else:
            d = math.radians(140 * c)
            elbow = (shj[0], shj[1] + UPPER, shj[2])
            wrist = (elbow[0], elbow[1] + FORE * math.cos(d), elbow[2] + FORE * math.sin(d))
        j[el], j[wr] = elbow, wrist
    sc = ((j[pose.L_SH][0] + j[pose.R_SH][0]) / 2, j[pose.L_SH][1], j[pose.L_SH][2])
    j[pose.NOSE] = (sc[0], sc[1] - 0.17, sc[2] + 0.08)
    return build(j, 0.0, 1.0 + 0.3)


def plank(elbow_deg):
    """Side-on push-up position: body along x, near arm (left) seen, far arm (right) hidden."""
    floor, j = 0.0, {}
    e = math.radians(elbow_deg)
    reach = math.sqrt(UPPER**2 + FORE**2 - 2 * UPPER * FORE * math.cos(e))  # shoulder to wrist
    wx = -0.10
    for z, vis, sh, el, wr, hip, an in ((-0.10, 1.0, pose.L_SH, pose.L_EL, pose.L_WR, pose.L_HIP, pose.L_AN), (0.10, 0.3, pose.R_SH, pose.R_EL, pose.R_WR, pose.R_HIP, pose.R_AN)):
        wrist = (wx, floor, z)
        shy = floor - math.sqrt(max(reach**2 - 0.05**2, 1e-6))
        shoulder = (wx - 0.05, shy, z)
        # elbow: the point UPPER from the shoulder and FORE from the wrist (the one behind the arm)
        dx, dy = wrist[0] - shoulder[0], wrist[1] - shoulder[1]
        d = math.hypot(dx, dy)
        a = (UPPER**2 - FORE**2 + d**2) / (2 * d)
        h = math.sqrt(max(UPPER**2 - a**2, 0))
        mx, my = shoulder[0] + a * dx / d, shoulder[1] + a * dy / d
        elbow = (mx + h * dy / d, my - h * dx / d, z)
        hipj = (shoulder[0] + TORSO, shy + 0.04, z)
        ankle = (shoulder[0] + TORSO + THIGH + SHIN, shy + 0.10, z)
        j[sh], j[el], j[wr], j[hip], j[an] = (*shoulder, vis), (*elbow, vis), (*wrist, vis), (*hipj, vis), (*ankle, vis)
    return build(j, 0.0, 1.5)


def smooth(t):
    return (1 - math.cos(2 * math.pi * t)) / 2


def frames(make, reps, peak=1.0, per_rep=18, rest=5):
    """make(s) -> (lm, wl); s goes 0 -> peak -> 0 for each rep, with a short rest between."""
    out = [make(0.0)] * rest
    for _ in range(reps):
        out += [make(peak * smooth(k / per_rep)) for k in range(per_rep)] + [make(0.0)] * rest
    return out


EXERCISE = {
    "squat": lambda s: standing(squat=s),
    "curl": lambda s: standing(curl=(s, s)),
    "press": lambda s: standing(press=s),
}
ANGLE = lambda s: 175 - 105 * s  # push-up elbow: 175 (locked) down to 70
EXERCISE["pushup"] = lambda s: plank(ANGLE(s))


CLOCK = {"t": 1000.0}


def play(fr, selected, moves=None, record=False):
    """Run frames through all four detectors the way pose.py does. Returns counts, faults, verdicts."""
    CLOCK["t"] += 30  # time only moves forward, as in real use
    clock = CLOCK
    pose.time = types.SimpleNamespace(time=lambda: clock["t"])
    dets = {ex: pose.Reps(ex) for ex in pose.EXERCISES}
    counts = {ex: 0 for ex in pose.EXERCISES}
    faults, verdicts, wrong = [], [], []
    for lm, wl in fr:
        clock["t"] += 1 / FPS
        if moves:
            moves.track(lm, clock["t"], ASPECT)
        for ex, det in dets.items():
            started = det.started
            done, fault = det.update(lm, wl, ASPECT)
            if ex == selected and fault:
                faults.append(fault)
            if done and ex != selected and moves and not record:
                move, score = moves.classify(moves.segment(started))  # as pose.py: a different exercise
                if move == ex and score > 0.5:
                    wrong.append(ex)
            if done:
                counts[ex] += 1
                if ex == selected and moves:
                    seg = moves.segment(started)
                    if record:
                        moves.save(ex, seg)
                    else:
                        verdicts.append(moves.classify(seg)[0])
    play.wrong = wrong
    return counts, faults, verdicts


ok = True


def check(label, got, want):
    global ok
    good = got == want
    ok &= good
    print(("ok   " if good else "FAIL ") + f"{label}: {got}" + ("" if good else f"   (want {want})"))


print("== each exercise counts its own reps, and no other exercise counts them")
for ex, make in EXERCISE.items():
    counts, faults, _ = play(frames(make, 5), ex)
    check(f"{ex:6s} x5", {k: v for k, v in counts.items() if v}, {ex: 5})

print("== real MediaPipe 3D is poor: curls count when the 3D elbow stalls, push-ups need no 3D")
stalled = [(lm, wl) for (lm, _), (_, wl) in zip(frames(EXERCISE["curl"], 5), frames(EXERCISE["curl"], 5, peak=0.75))]
check("curl x5, 3D elbow stalls at 75 deg", play(stalled, "curl")[0]["curl"], 5)
check("push-up x5, 3D stuck standing", play([(lm, standing()[1]) for lm, _ in frames(EXERCISE["pushup"], 5)], "pushup")[0]["pushup"], 5)

print("== partial and one-sided movements do not count")
check("curl, left arm only", play(frames(lambda s: standing(curl=(s, 0.0)), 4), "curl")[0]["curl"], 0)
check("press, one arm only (right arm stays racked)", play(frames(lambda s: standing(press=0.0), 4), "press")[0]["press"], 0)
check("push-up, half way down (elbow stays > 100)", play(frames(EXERCISE["pushup"], 4, peak=0.55), "pushup")[0]["pushup"], 0)
check("standing, arms hanging, 10 s", sum(play([standing()] * 120, "curl")[0].values()), 0)

print("== squat form faults")
check("deep squat: no fault", play(frames(EXERCISE["squat"], 3), "squat")[1], [])
check("shallow squat: depth warning on each rep", play(frames(EXERCISE["squat"], 3, peak=0.6), "squat")[1], ["depth"] * 3)
check("knees caving in: kneesOut once per rep", play(frames(lambda s: standing(squat=s, knee_in=True), 3), "squat")[1], ["kneesOut"] * 3)

print("== DollarPy tells the four apart (record 3 reps each, then recognise)")
pose.TEMPLATES = Path(tempfile.mkdtemp())
moves = pose.Moves()
for ex, make in EXERCISE.items():
    for peak in (0.9, 1.0, 0.95):
        play(frames(make, 1, peak=peak), ex, moves, record=True)
for ex, make in EXERCISE.items():
    _, _, verdicts = play(frames(make, 3, peak=0.97), ex, moves)
    check(f"{ex:6s} recognised as", verdicts, [ex] * 3)

print("== 'Wrong move': select one exercise, do another, and exactly that one is flagged")
for selected in EXERCISE:
    for doing, make in EXERCISE.items():
        if doing == selected:
            continue
        play(frames(make, 3, peak=0.97), selected, moves)
        check(f"selected {selected:6s} doing {doing:6s}", play.wrong, [doing] * 3)
play(frames(EXERCISE["curl"], 3, peak=0.97), "curl", moves)
check("selected curl doing curl: nothing flagged", play.wrong, [])

print("== weighted exercises need the bottle in view")
check("curl, bottle seen 0.5 s ago, counts", pose.holding_ok("curl", 99.5, 100.0), True)
check("curl, no bottle for 10 s, ignored", pose.holding_ok("curl", 90.0, 100.0), False)
check("curl, bottle never seen, ignored", pose.holding_ok("curl", -1e9, 100.0), False)
check("squat never needs a bottle", pose.holding_ok("squat", -1e9, 100.0), True)

print("\nALL GOOD" if ok else "\nFAILURES ABOVE")
sys.exit(0 if ok else 1)
