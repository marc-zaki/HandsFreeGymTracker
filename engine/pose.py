"""Pose: MediaPipe skeleton tracking on the phone's camera frames → app events.

Sends (same contract as app/src/events.ts):
  distance {m}      estimated from shoulder width in the frame (calibrate with --k)
  pose:still        the body held still for 1 s
  bodyLost          no body for 1 s
  rep               one repetition of the current exercise (screen 04 only)
  fault {kind}      kneesOut (knees caving in) or depth (squat too shallow)
  hand {x, y, shape} where the palm is (0..1, camera coordinates), ~12 times a second
  gesture {g}       thumbsUp / thumbsDown / palm (held, and held still), point
                    (near screens only: during a set the hands hold the weight)
  rep {move, score} the rep (squat, curl, press or push-up), classified by DollarPy from the paths the wrists and hips drew
  move {exercise}   reps of a different exercise than the one selected ("Wrong move")

Record DollarPy templates: pick the exercise in the app, start with --record, do ~5 reps.
Each rep is saved to engine/templates/<exercise>/.

Run:  ~/.conda/envs/HCI_Project/bin/python engine/pose.py [--k 0.43] [--show] [--record] [--debug]
"""

import argparse
import base64
import json
import math
import os
import threading
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import (
    GestureRecognizer,
    GestureRecognizerOptions,
    PoseLandmarker,
    PoseLandmarkerOptions,
    RunningMode,
)

from dollarpy import Point, Recognizer, Template

from link import Link

MODEL = Path(__file__).parent / "models" / "pose_landmarker_lite.task"
GESTURE_MODEL = Path(__file__).parent / "models" / "gesture_recognizer.task"
NEAR_SCREENS = {"00", "01", "02", "06", "end"}
TEMPLATES = Path(__file__).parent / "templates"
EXERCISES = ("squat", "curl", "press", "pushup")
# Weighted exercises only count while YOLO (vision.py) saw the bottle/dumbbell in the last HOLD_S
# seconds (HOLD_S): an air curl is not a curl. start.sh empties this when the vision part is not running.
NEED_OBJECT = {e for e in os.environ.get("NEED_OBJECT", "curl,press").split(",") if e}
# A small bottle at 2.5 m is often missed for a moment (hands cover it at the hips), so a sighting
# stays valid this long; air curls (no sighting at all) are still refused.
HOLD_S = float(os.environ.get("HOLD_S", "8"))
CURL_EXTENDED = 135  # degrees: both elbows above this = arms back down


def holding_ok(exercise: str, object_at: float, now: float) -> bool:
    return exercise not in NEED_OBJECT or now - object_at <= HOLD_S

# MediaPipe Pose landmark indices
NOSE, L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 0, 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN = 23, 24, 25, 26, 27, 28


def angle(a, b, c, aspect: float = 1.0) -> float:
    """Angle at b, in degrees, between b→a and b→c, in the image (aspect: frame height / width)."""
    v1 = (a.x - b.x, (a.y - b.y) * aspect)
    v2 = (c.x - b.x, (c.y - b.y) * aspect)
    cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2) + 1e-9)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def body_visible(lm) -> bool:
    """A body is in view if a shoulder and a hip are visible. One side is enough: side-on (a
    plank) the far shoulder and hip are hidden behind the near ones."""
    return max(lm[L_SH].visibility, lm[R_SH].visibility) > 0.5 and max(lm[L_HIP].visibility, lm[R_HIP].visibility) > 0.5


def in_plank(lm) -> bool:
    """Shoulders, hips and ankles roughly level in the image: a side-on plank (push-up position)."""
    sh_y, sh_x = (lm[L_SH].y + lm[R_SH].y) / 2, (lm[L_SH].x + lm[R_SH].x) / 2
    an_y, an_x = (lm[L_AN].y + lm[R_AN].y) / 2, (lm[L_AN].x + lm[R_AN].x) / 2
    return abs(an_y - sh_y) < 0.6 * abs(an_x - sh_x)


def body_scale(lm, aspect: float) -> float:
    """How big the body looks, in "shoulder widths" (for the distance guess). Standing, from the
    shoulder width, as always. In a side-on plank the shoulders overlap and look paper-thin, so the
    torso length is used instead, scaled to match (a torso is about 1.25 shoulder widths)."""
    if in_plank(lm):
        sx, sy = (lm[L_SH].x + lm[R_SH].x) / 2, (lm[L_SH].y + lm[R_SH].y) / 2
        hx, hy = (lm[L_HIP].x + lm[R_HIP].x) / 2, (lm[L_HIP].y + lm[R_HIP].y) / 2
        return math.hypot(sx - hx, (sy - hy) * aspect) * 0.8
    return math.hypot(lm[L_SH].x - lm[R_SH].x, (lm[L_SH].y - lm[R_SH].y) * aspect)


def angle3(a, b, c) -> float:
    """Angle at b, in degrees, in 3D. MediaPipe's world landmarks are metres from the body centre,
    so the angle does not depend on which way the person faces the camera (a squat seen from the
    front barely changes in the image, but its knees travel towards the camera)."""
    v1 = (a.x - b.x, a.y - b.y, a.z - b.z)
    v2 = (c.x - b.x, c.y - b.y, c.z - b.z)
    cos = sum(p * q for p, q in zip(v1, v2)) / (math.sqrt(sum(p * p for p in v1)) * math.sqrt(sum(p * p for p in v2)) + 1e-9)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


class Reps:
    """Counts reps with a two-threshold state machine on one joint angle (Phase I: a bicep curl
    rep is the elbow going from above 160° to below 40°). Hysteresis stops jitter double-counting."""

    def __init__(self, exercise: str):
        self.exercise = exercise
        self.down = False  # in the "working" half of the rep
        self.started = 0.0  # when the rep began (last time at rest), to cut its path out of the trail
        self.rest_t = time.time()  # the last time the body was at rest, before the working half
        self.lowest = 180.0
        self.knees_in = False
        self.last: dict[str, float] = {}

    def update(self, lm, wl=None, aspect: float = 4 / 3):
        """Returns (rep_done, fault_kind_or_None). lm: image landmarks (positions, visibility);
        wl: world landmarks (3D joint angles). Without world landmarks, angles fall back to 2D."""
        flat = lambda a, b, c: angle(lm[a], lm[b], lm[c], aspect)
        ang = (lambda a, b, c: angle3(wl[a], wl[b], wl[c])) if wl else flat
        self.last = {}  # the signal being watched, for --debug
        if self.exercise == "curl":
            # Both arms: curled means BOTH elbows bent, finished means BOTH back down. A one-arm
            # curl (or a hand waved in front of the camera) never completes a rep.
            # Facing the camera the forearm swings towards it, along the depth MediaPipe guesses
            # worst: the 3D angle stalls around 60-90 deg. In the image the wrist rises to the
            # shoulder and the angle closes, so an elbow counts as bent in whichever view sees it.
            left = min(ang(L_SH, L_EL, L_WR), flat(L_SH, L_EL, L_WR))
            right = min(ang(R_SH, R_EL, R_WR), flat(R_SH, R_EL, R_WR))
            self.last = {"elbowL": left, "elbowR": right}
            # "Extended" is 135, not a locked-out 150: arms hanging with a weight read 138-156 deg
            # from a phone 2.5 m away (measured), so 150 left real reps unfinished.
            if not self.down and min(left, right) > CURL_EXTENDED:
                self.rest_t = time.time()
            if not self.down and max(left, right) < 55:
                self.down, self.started = True, self.rest_t
            elif self.down and min(left, right) > CURL_EXTENDED:
                self.down = False
                return True, None
        elif self.exercise == "press":
            # Wrists against the shoulders, in torso lengths (so distance does not matter): racked
            # at the shoulders the wrists are about level with them (lift ~0.1 to 0.4); locked out
            # overhead they are about a torso above (lift ~1.0). Both arms, as with the curl.
            sx, sy = (lm[L_SH].x + lm[R_SH].x) / 2, (lm[L_SH].y + lm[R_SH].y) / 2
            hx, hy = (lm[L_HIP].x + lm[R_HIP].x) / 2, (lm[L_HIP].y + lm[R_HIP].y) / 2
            torso = max(math.hypot(sx - hx, (sy - hy) * aspect), 0.05)
            lifts = [(sy - lm[i].y) * aspect / torso for i in (L_WR, R_WR)]
            elbows = min(ang(L_SH, L_EL, L_WR), ang(R_SH, R_EL, R_WR))
            self.last = {"liftL": lifts[0], "liftR": lifts[1], "elbowMin": elbows}
            if not self.down and max(lifts) < 0.55:
                self.rest_t = time.time()  # racked at the shoulders
            if not self.down and min(lifts) > 0.85 and elbows > 135:
                self.down, self.started = True, self.rest_t  # locked out overhead
            elif self.down and max(lifts) < 0.55:
                self.down = False  # back at the shoulders: one rep
                return True, None
        elif self.exercise == "pushup":
            # Only counts in a side-on plank (shoulders, hips and ankles roughly level), so standing
            # arm movements are never a push-up. The elbow angle comes from the arm the camera sees
            # best (the near arm); down is below 100 degrees, back up is above 150. Measured in the
            # image: side-on the arm bends in the image plane, and MediaPipe's 3D guess for a body
            # lying down is poor.
            if not in_plank(lm):
                self.down = False
                return False, None
            arms = [(sum(lm[i].visibility for i in joints), flat(*joints)) for joints in ((L_SH, L_EL, L_WR), (R_SH, R_EL, R_WR))]
            a = max(arms)[1]
            self.last = {"elbow": a}
            if not self.down and a > 150:
                self.rest_t = time.time()
            if not self.down and a < 100:
                self.down, self.started = True, self.rest_t
            elif self.down and a > 150:
                self.down = False
                return True, None
        else:  # squat (default)
            a = min(ang(L_HIP, L_KN, L_AN), ang(R_HIP, R_KN, R_AN))
            self.last = {"knee": a}
            if self.down:
                self.lowest = min(self.lowest, a)
                # Knees caving in: knees closer together than the ankles near the bottom.
                # Reported the moment it happens, so the correction lands mid-rep.
                if not self.knees_in and a < 130 and abs(lm[L_KN].x - lm[R_KN].x) < 0.8 * abs(lm[L_AN].x - lm[R_AN].x):
                    self.knees_in = True
                    return False, "kneesOut"
            if not self.down and a > 158:
                self.rest_t = time.time()
            if not self.down and a < 135:
                self.down, self.lowest, self.knees_in, self.started = True, a, False, self.rest_t
            elif self.down and a > 158:
                self.down = False
                return True, "depth" if self.lowest > 105 and not self.knees_in else None
        return False, None


class SafeRecognizer(Recognizer):
    """dollarpy's resample inserts into the list it is given (so stored templates grow on every
    call) and can come up a point short. Resample a copy and pad to exactly n points."""

    def _resample(self, points, n):
        copy = Template(points.name, list(points)) if isinstance(points, Template) else list(points)
        out = super()._resample(copy, n)
        out = list(out)
        while len(out) < n:
            out.append(Point(out[-1].x, out[-1].y, out[-1].stroke_id))
        return Template(points.name, out[:n]) if isinstance(points, Template) else out[:n]


class Moves:
    """DollarPy ($P point-cloud recognizer) over the paths drawn during one rep: left wrist,
    right wrist, both elbows and the hip centre, each a stroke, relative to the shoulders and scaled by torso
    width so where you stand and how far away you are don't matter."""

    def __init__(self):
        self.trail: list[tuple[float, float, float, int]] = []  # (time, x, y, stroke)
        self.load()

    def load(self):
        templates = []
        for f in sorted(TEMPLATES.glob("*/*.json")):
            templates.append(Template(f.parent.name, [Point(x, y, k) for x, y, k in json.loads(f.read_text())]))
        self.recognizer = SafeRecognizer(templates) if templates else None
        counts = {ex: len(list((TEMPLATES / ex).glob("*.json"))) for ex in EXERCISES}
        print(f"dollarpy templates: {counts}")

    def track(self, lm, now: float, aspect: float):
        cx, cy = (lm[L_SH].x + lm[R_SH].x) / 2, (lm[L_SH].y + lm[R_SH].y) / 2
        # Scale by torso length (shoulder centre to hip centre): steady facing the camera, side-on
        # and in a plank, where shoulder width collapses.
        hx, hy = (lm[L_HIP].x + lm[R_HIP].x) / 2, (lm[L_HIP].y + lm[R_HIP].y) / 2
        w = max(math.hypot(cx - hx, (cy - hy) * aspect), 0.05)
        # One path per body part, relative to the shoulder centre and scaled by torso length:
        # left wrist, right wrist, left elbow, right elbow, hip centre. (Parts that do not move
        # in an exercise add nothing; the moving ones draw the exercise's shape.)
        nx = lambda x: (x - cx) / w
        ny = lambda y: (y - cy) * aspect / w
        parts = ((0, lm[L_WR].x, lm[L_WR].y), (1, lm[R_WR].x, lm[R_WR].y), (2, lm[L_EL].x, lm[L_EL].y), (3, lm[R_EL].x, lm[R_EL].y), (4, hx, hy))
        for k, x, y in parts:
            self.trail.append((now, nx(x), ny(y), k))
        self.trail = [p for p in self.trail if now - p[0] < 6]

    def segment(self, since: float) -> list[list[float]]:
        # From leaving the rest position to getting back to it; grouped stroke by stroke, since
        # $P walks each stroke as one continuous path.
        pts = [[x, y, k] for t, x, y, k in self.trail if t >= since]
        return sorted(pts, key=lambda p: p[2])

    def classify(self, seg) -> tuple[str | None, float]:
        if not self.recognizer or len(seg) < 12:
            return None, 0.0
        name, score = self.recognizer.recognize([Point(x, y, k) for x, y, k in seg])
        return name, round(score, 2)

    def save(self, exercise: str, seg) -> None:
        folder = TEMPLATES / exercise
        folder.mkdir(parents=True, exist_ok=True)
        n = len(list(folder.glob("*.json"))) + 1
        (folder / f"{n:02d}.json").write_text(json.dumps([[round(x, 4), round(y, 4), k] for x, y, k in seg]))
        print(f"saved template {exercise} #{n} ({len(seg)} points)")
        self.load()


class Gestures:
    """Turns MediaPipe gesture labels into app gestures.

    Two kinds, kept apart so one is never mistaken for the other:
      poses   thumbsUp / thumbsDown / palm / point: the hand SHAPE, held and held STILL
              (Phase I: a thumbs up only counts after 500 ms). A moving hand is never a pose.
      swipes  the hand MOVING: sideways (swipeL/R) or up/down (swipeU/D, for the number picker),
              whatever the hand shape. A curled hand moving up can read as a thumb to the
              recogniser; the movement wins, and a swipe cancels any pose being timed.
    """

    HOLD = {"Thumb_Up": ("thumbsUp", 0.5), "Thumb_Down": ("thumbsDown", 0.5), "Open_Palm": ("palm", 1.0), "Pointing_Up": ("point", 0.3)}
    STILL = 0.05  # a held pose may drift at most this much (fraction of the frame)
    SWIPE_DX, SWIPE_DY = 0.22, 0.15  # net movement, as a fraction of the frame
    SWIPE_S = 0.8  # ...within this long (a relaxed swipe is about half a second)
    SETTLE_S = 0.6  # movement while a hand is first coming into view is the raise, not a swipe
    GAP_S = 0.4  # tracking drops the hand for a frame or two when it moves fast: keep going
    AFTER_SWIPE_S = 1.0  # no poses right after a swipe (the hand is still travelling)
    VERTICAL = False  # up/down swipes proved too fragile at the camera's frame rate; the number picker points instead
    HORIZONTAL = False  # sideways swipes were misread as thumbs up; every list is browsed by pointing now

    def __init__(self):
        self.label, self.since, self.fired = None, 0.0, False
        self.hold: list[tuple[float, float, float]] = []  # hand positions while this pose is held
        self.trail: list[tuple[float, float, float]] = []  # (time, palm x, palm y) for swipes
        self.swiped_at = float("-inf")
        self.appeared: float | None = None
        self.settled = False
        self.last_seen = 0.0
        self.stats = {"frames": 0, "max_dx": 0.0, "max_dy": 0.0}  # printed with the fps line, for tuning

    def update(self, label: str | None, wrist: tuple[float, float] | None, now: float) -> str | None:
        if label != self.label:
            self.label, self.since, self.fired, self.hold = label, now, False, []
        if wrist is None:
            if self.last_seen and now - self.last_seen > self.GAP_S:
                self.trail.clear()
                self.appeared, self.settled = None, False
            return None
        self.last_seen = now
        if self.appeared is None:
            self.appeared = now

        # ---- poses: the shape, held, and held still
        if label in self.HOLD and not self.fired:
            self.hold.append((now, wrist[0], wrist[1]))
            name, secs = self.HOLD[label]
            if now - self.since >= secs and now - self.swiped_at > self.AFTER_SWIPE_S:
                xs, ys = [p[1] for p in self.hold], [p[2] for p in self.hold]
                if max(xs) - min(xs) < self.STILL and max(ys) - min(ys) < self.STILL:
                    self.fired = True
                    self.hold = []
                    return name
                # The hand is moving: that is not a held pose, so start timing again from here.
                self.since, self.hold = now, [(now, wrist[0], wrist[1])]

        # ---- swipes: the movement, whatever the shape
        self.trail = [p for p in self.trail if now - p[0] < self.SWIPE_S] + [(now, wrist[0], wrist[1])]
        dx = self.trail[-1][1] - self.trail[0][1]
        dy = self.trail[-1][2] - self.trail[0][2]
        self.stats["frames"] += 1
        self.stats["max_dx"] = max(self.stats["max_dx"], abs(dx))
        self.stats["max_dy"] = max(self.stats["max_dy"], abs(dy))
        if not self.settled:
            if now - self.appeared >= self.SETTLE_S:
                # Past the raise: forget it, so only movement from here on can be a swipe.
                self.settled, self.trail = True, [self.trail[-1]]
            return None
        if now - self.swiped_at < 0.8:
            return None
        # The dominant direction wins, so a diagonal wobble is not a swipe.
        if self.HORIZONTAL and abs(dx) > self.SWIPE_DX and abs(dx) > 1.5 * abs(dy):
            return self._swiped(now, "swipeL" if dx > 0 else "swipeR")  # front camera: unmirrored
        if self.VERTICAL and abs(dy) > self.SWIPE_DY and abs(dy) > 1.5 * abs(dx):
            return self._swiped(now, "swipeU" if dy < 0 else "swipeD")  # image y grows downward
        return None

    def _swiped(self, now: float, name: str) -> str:
        self.swiped_at, self.trail = now, []
        self.fired, self.hold = True, []  # whatever pose was being timed is cancelled
        return name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=float, default=0.43, help="distance calibration: metres × shoulder width")
    ap.add_argument("--show", action="store_true", help="show the frames and skeleton in a window")
    ap.add_argument("--debug", action="store_true", help="during a set, print the angle being watched (4 times a second)")
    ap.add_argument("--record", action="store_true", help="save each rep as a DollarPy template for the selected exercise")
    args = ap.parse_args()

    link = Link("pose")
    latest: dict = {}  # newest frame only: if processing falls behind, old frames are dropped
    state = {"screen": "", "exercise": "squat", "technique": "both", "object_at": -1e9}  # technique: study mode
    cond = threading.Condition()

    def receive():
        for msg in link.messages():
            if msg["kind"] == "frame":
                with cond:
                    latest["frame"] = msg
                    cond.notify()
            elif msg["kind"] == "screen":
                state["screen"] = msg.get("id", "")
                state["exercise"] = msg.get("exercise") or "squat"
            elif msg["kind"] == "event":  # vision.py's tracked object: the bottle is in view
                state["object_at"] = time.time()
            elif msg["kind"] == "mode":  # the study logger: "gesture", "object" or "both"
                state["technique"] = msg.get("technique", "both")
                print(f"pose: technique = {state['technique']}")

    threading.Thread(target=receive, daemon=True).start()

    landmarker = PoseLandmarker.create_from_options(
        PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(MODEL)), running_mode=RunningMode.VIDEO)
    )

    recognizer = GestureRecognizer.create_from_options(
        GestureRecognizerOptions(base_options=BaseOptions(model_asset_path=str(GESTURE_MODEL)), running_mode=RunningMode.VIDEO)
    )
    gestures = Gestures()
    moves = Moves()

    detectors: dict[str, Reps] = {}
    rep_screen = ""
    dist = None
    sent_dist = None
    last_dist_at = 0.0
    last_hand_at = 0.0
    last_debug = 0.0
    lost_since = None
    lost_sent = False
    still_since = None
    still_sent_at = 0.0
    still_screen = ""
    motion = 0.0
    prev = None
    frames, fps_t = 0, time.time()
    t0 = time.time()

    while True:
        with cond:
            cond.wait_for(lambda: "frame" in latest)
            msg = latest.pop("frame")
        img = cv2.imdecode(np.frombuffer(base64.b64decode(msg["jpg"]), np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue
        now = time.time()
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        ts = int((now - t0) * 1000)
        result = landmarker.detect_for_video(image, ts)

        # Hand gestures, near screens only, and not while the study tests object control alone.
        if state["screen"] in NEAR_SCREENS and state["technique"] != "object":
            g = recognizer.recognize_for_video(image, ts)
            label = g.gestures[0][0].category_name if g.gestures and g.gestures[0][0].score > 0.6 else None
            # Palm centre (wrist + the four knuckles): steadier than the wrist alone.
            palm = [g.hand_landmarks[0][i] for i in (0, 5, 9, 13, 17)] if g.hand_landmarks else None
            wrist = (sum(p.x for p in palm) / 5, sum(p.y for p in palm) / 5) if palm else None
            if fired := gestures.update(label, wrist, now):
                link.event(type="gesture", g=fired)
            # The hand cursor: where the palm is, ~12 times a second, for the app to draw and point with.
            if wrist and now - last_hand_at > 0.08:
                link.event(type="hand", x=round(wrist[0], 3), y=round(wrist[1], 3), shape=label)
                last_hand_at = now
            if args.show and wrist:
                cv2.circle(img, (int(wrist[0] * img.shape[1]), int(wrist[1] * img.shape[0])), 14, (0, 200, 255), 3)
                cv2.putText(img, label or "hand", (int(wrist[0] * img.shape[1]) + 18, int(wrist[1] * img.shape[0])), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)
        frames += 1
        if now - fps_t > 5:
            hand = gestures.stats
            print(
                f"pose: {frames / (now - fps_t):.1f} fps, distance {dist and round(dist, 2)} m, screen {state['screen']}, "
                f"motion {motion:.4f}, hand frames {hand['frames']}, biggest move dx {hand['max_dx']:.2f} dy {hand['max_dy']:.2f}"
            )
            gestures.stats = {"frames": 0, "max_dx": 0.0, "max_dy": 0.0}
            frames, fps_t = 0, now

        lm = result.pose_landmarks[0] if result.pose_landmarks else None
        wl = result.pose_world_landmarks[0] if result.pose_world_landmarks else None
        visible = lm is not None and body_visible(lm)

        # Leaving the frame: 1 s without a body.
        if not visible:
            lost_since = lost_since or now
            if now - lost_since > 1 and not lost_sent:
                link.event(type="bodyLost")
                lost_sent = True
            prev, still_since, still_sent_at = None, None, 0.0
            if args.show:
                cv2.imshow("pose", img), cv2.waitKey(1)
            continue
        lost_since, lost_sent = None, False

        # Distance from shoulder width (always in view, near or far). Smoothed, sent on change.
        width = body_scale(lm, img.shape[0] / img.shape[1])
        raw = args.k / max(width, 0.02)
        dist = raw if dist is None else 0.7 * dist + 0.3 * raw
        if (sent_dist is None or abs(dist - sent_dist) > 0.15) and now - last_dist_at > 0.5:
            link.event(type="distance", m=round(dist, 2))
            sent_dist, last_dist_at = dist, now

        # Holding still: key joints move less than 1% of the frame for 1 s.
        pts = np.array([(lm[i].x, lm[i].y) for i in (L_SH, R_SH, L_HIP, R_HIP, L_KN, R_KN)])
        motion = 0.0 if prev is None else float(np.abs(pts - prev).mean())
        moving = motion > 0.015
        prev = pts
        # Stillness restarts on every screen change, so the screen that is waiting for it
        # (03b "Hold still") gets a full second of it, not a message sent before it opened.
        if state["screen"] != still_screen:
            still_screen, still_since, still_sent_at = state["screen"], None, 0.0
        if moving:
            still_since, still_sent_at = None, 0.0
        else:
            still_since = still_since or now
            # Repeated once a second while still: only the screens that care react to it.
            if now - still_since > 1 and now - still_sent_at > 1:
                link.event(type="pose:still")
                still_sent_at = now

        # Reps and form, only during a live set. All three exercises are watched: the selected one
        # counts reps; the others only notice reps of the wrong exercise.
        moves.track(lm, now, img.shape[0] / img.shape[1])
        if state["screen"] == "04":
            selected = state["exercise"] if state["exercise"] in EXERCISES else "squat"
            if rep_screen != "04":
                detectors = {ex: Reps(ex) for ex in EXERCISES}
            for ex, det in detectors.items():
                started = det.started
                done, fault = det.update(lm, wl, img.shape[0] / img.shape[1])
                if args.debug and ex == selected and now - last_debug > 0.25:
                    last_debug = now
                    print(f"  {ex}: " + "  ".join(f"{k} {v:.0f}" for k, v in det.last.items()) + f"  {'DOWN' if det.down else 'up'}")
                if ex == selected:
                    if fault:  # the app ties a fault to the rep in progress, so it goes first
                        link.event(type="fault", kind=fault)
                    if done and not holding_ok(ex, state["object_at"], now):
                        print(f"rep ignored: {ex} needs the bottle in view (none seen)")
                        link.event(type="noObject")
                    elif done:
                        seg = moves.segment(started)
                        if args.record:
                            moves.save(ex, seg)
                        move, score = moves.classify(seg)
                        print(f"rep: {ex}, dollarpy says {move} ({score})")
                        link.event(type="rep", move=move, score=score)
                        if move is not None:
                            link.event(type="action", source="skeleton", move=move, score=score)
                elif done:
                    move, score = moves.classify(moves.segment(started))
                    if move == ex and score > 0.5:
                        print(f"wrong move: {ex} while {selected} is selected ({score})")
                        link.event(type="move", exercise=ex)
        rep_screen = state["screen"]

        if args.show:
            for p in lm:
                cv2.circle(img, (int(p.x * img.shape[1]), int(p.y * img.shape[0])), 3, (0, 255, 0), -1)
            cv2.imshow("pose", img), cv2.waitKey(1)


if __name__ == "__main__":
    main()
