"""Gaze: where on the phone screen the user is looking, from the iris (MediaPipe Face Landmarker).

The face landmarker gives 478 points, including both irises (468-477). For each eye, the iris
centre's position between the eye corners (horizontal) and between the lids (vertical) is a ratio
in 0..1. Those ratios are mapped to screen coordinates by self-calibration: the range of ratios
seen recently (5th to 95th percentile) is stretched over the screen, so the mapping adapts to the
user, their distance and the phone's angle. Rough by design: the app uses a 3 x 4 grid, not pixels.

  gaze {x, y, cell}       ~6 a second on near screens; x, y in 0..1 of the screen; cell = row*3 + col

The app turns these into a heatmap per screen (saved in the profile), highlights the region looked
at most, and on the next session moves the main controls there (adaptive interface).

Model: engine/models/face_landmarker.task
  https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
Run:  python engine/gaze.py [--flip-x] [--show]
"""

import argparse
from collections import deque
from pathlib import Path

MODEL = Path(__file__).parent / "models" / "face_landmarker.task"
NEAR_SCREENS = {"00", "01", "02", "05", "06", "end"}
COLS, ROWS = 3, 4
# (outer corner, inner corner, upper lid, lower lid, iris centre) for each eye
EYES = ((33, 133, 159, 145, 468), (263, 362, 386, 374, 473))


def eye_ratios(lm) -> tuple[float, float]:
    hs, vs = [], []
    for outer, inner, up, down, iris in EYES:
        o, i, u, d, c = lm[outer], lm[inner], lm[up], lm[down], lm[iris]
        width = i.x - o.x
        height = d.y - u.y
        if abs(width) < 1e-4 or abs(height) < 1e-4:
            continue
        hs.append((c.x - o.x) / width)
        vs.append((c.y - u.y) / height)
    if not hs:
        return 0.5, 0.5
    # the two eyes' horizontal ratios run in opposite directions (outer corners on opposite sides)
    h = (hs[0] + (1 - hs[1])) / 2 if len(hs) == 2 else hs[0]
    return h, sum(vs) / len(vs)


class Calibrator:
    """Maps raw ratios to 0..1 using the recent spread of the user's own gaze."""

    def __init__(self, n=240):
        self.hs, self.vs = deque(maxlen=n), deque(maxlen=n)

    @staticmethod
    def _stretch(v, data):
        s = sorted(data)
        lo, hi = s[int(0.05 * (len(s) - 1))], s[int(0.95 * (len(s) - 1))]
        return min(1.0, max(0.0, (v - lo) / (hi - lo))) if hi - lo > 1e-3 else 0.5

    def map(self, h, v):
        self.hs.append(h)
        self.vs.append(v)
        if len(self.hs) < 30:  # still learning the range
            return None
        return self._stretch(h, self.hs), self._stretch(v, self.vs)


def cell_of(x: float, y: float) -> int:
    return min(ROWS - 1, int(y * ROWS)) * COLS + min(COLS - 1, int(x * COLS))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--flip-x", action="store_true", help="if looking left moves the dot right")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()

    import time

    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode

    from part import FramePart

    part = FramePart("gaze")
    marker = FaceLandmarker.create_from_options(FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(MODEL)), running_mode=RunningMode.VIDEO, num_faces=1))
    cal = Calibrator()
    sx = sy = None
    last_sent, t0 = 0.0, time.time()

    for img, now in part.frames():
        if part.screen not in NEAR_SCREENS:
            continue
        res = marker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(img, cv2.COLOR_BGR2RGB)), int((now - t0) * 1000))
        if not res.face_landmarks:
            continue
        mapped = cal.map(*eye_ratios(res.face_landmarks[0]))
        if not mapped:
            continue
        x, y = mapped
        if not args.flip_x:
            x = 1 - x  # the camera faces the user: their right is the image's left
        sx = x if sx is None else 0.6 * sx + 0.4 * x  # smooth the jitter
        sy = y if sy is None else 0.6 * sy + 0.4 * y
        if now - last_sent > 0.16:
            part.link.event(type="gaze", x=round(sx, 3), y=round(sy, 3), cell=cell_of(sx, sy))
            last_sent = now
        if args.show:
            H, W = img.shape[:2]
            for p in res.face_landmarks[0][468:478]:
                cv2.circle(img, (int(p.x * W), int(p.y * H)), 2, (255, 200, 0), -1)
            cv2.imshow("gaze", img), cv2.waitKey(1)


if __name__ == "__main__":
    main()
