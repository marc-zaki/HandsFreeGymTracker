"""
GazePipeline: landmarks in -> gaze {x, y, cell} out.

Stages per frame:
  1. combine_eyes   -> raw (h, v) with quality/fallback/disagreement
  2. head-motion    -> flag low-quality frames (don't calibrate on them)
  3. calibration    -> (optional) collect valid samples; P5/P95 normalize
  4. smoothing      -> EMA on normalized x, y
  5. grid + dwell   -> stable cell 0..11

The pure-logic pipeline never touches the camera or MediaPipe directly; it
accepts whatever landmark container get_xy() understands.
"""

import math

from .config import GazeConfig
from .eye_ratios import combine_eyes
from .calibration import PercentileCalibrator
from .grid import map_to_cell, EMASmoother, CellStabilizer
from .landmarks import RIGHT_EYE, LEFT_EYE, get_xy


def gaze_event_dict(result, ndigits=3):
    """Build the Phase IV gaze AppEvent dict, or None if not ready.

    Matches app/src/events.ts exactly:
        { type: 'gaze'; x: number; y: number; cell: number }
    x, y are normalized 0..1; cell = row*3 + col on a 3x4 grid. This dict is
    what the hub transport sends as JSON, e.g.
        {"type":"gaze","x":0.421,"y":0.55,"cell":4}
    """
    if result is None or result.get("x") is None or result.get("cell") is None:
        return None
    return {
        "type": "gaze",
        "x": round(float(result["x"]), ndigits),
        "y": round(float(result["y"]), ndigits),
        "cell": int(result["cell"]),
    }


def format_gaze_event(result):
    """Human-readable debug string (NOT the integration output).

    The integration output is gaze_event_dict() sent as JSON over the hub.
    """
    ev = gaze_event_dict(result)
    if ev is None:
        return None
    return "gaze {{x: {:.3f}, y: {:.3f}, cell: {}}}".format(
        ev["x"], ev["y"], ev["cell"])


class GazePipeline:
    def __init__(self, cfg=None):
        self.cfg = cfg or GazeConfig()
        self.calib = PercentileCalibrator(self.cfg)
        self.sx = EMASmoother(self.cfg.smooth_alpha)
        self.sy = EMASmoother(self.cfg.smooth_alpha)
        self.stab = CellStabilizer(self.cfg.dwell_frames)
        self.calibrating = False
        self._prev_ref = None
        self.last = None

    # --- calibration control ---
    def start_calibration(self):
        self.calibrating = True

    def stop_calibration(self):
        self.calibrating = False

    def reset_calibration(self):
        self.calib.reset()
        self.sx.reset()
        self.sy.reset()
        self.stab.reset()
        self._prev_ref = None

    def is_calibrated(self):
        return self.calib.ready()

    # --- helpers ---
    def _ref_point(self, landmarks):
        rx, ry = get_xy(landmarks, RIGHT_EYE["iris"])
        lx, ly = get_xy(landmarks, LEFT_EYE["iris"])
        return ((rx + lx) / 2.0, (ry + ly) / 2.0)

    def _blank(self, reason, extra=None):
        out = {
            "valid": False, "reason": reason,
            "x": None, "y": None, "cell": None,
            "raw_h": None, "raw_v": None, "used": "none",
            "disagreement": False, "head_motion": False,
            "calibrating": self.calibrating,
            "calibrated": self.calib.ready(),
            "calib_progress": self.calib.progress(),
        }
        if extra:
            out.update(extra)
        return out

    # --- main entry ---
    def process(self, landmarks):
        """Process one set of landmarks. Returns a result dict (never raises)."""
        if landmarks is None:
            out = self._blank("no_face")
            self.last = out
            return out

        try:
            res = combine_eyes(landmarks, self.cfg)
        except Exception as exc:                 # malformed landmarks
            out = self._blank("landmark_error", {"reason": "landmark_error"})
            self.last = out
            return out

        if not res.valid:
            out = self._blank(res.reason, {
                "raw_h": res.h, "raw_v": res.v,
                "used": res.used, "disagreement": res.disagreement,
            })
            self.last = out
            return out

        # Head-motion quality check (iris-midpoint shift between frames).
        ref = self._ref_point(landmarks)
        motion = 0.0
        if self._prev_ref is not None:
            motion = math.hypot(ref[0] - self._prev_ref[0],
                                ref[1] - self._prev_ref[1])
        self._prev_ref = ref
        high_motion = motion > self.cfg.head_motion_max

        # Collect calibration samples only from good, low-motion frames.
        if self.calibrating and not high_motion:
            self.calib.add_sample(res.h, res.v)

        nx = self.calib.normalize_x(res.h)
        ny = self.calib.normalize_y(res.v)

        base = {
            "valid": True,
            "raw_h": res.h, "raw_v": res.v,
            "used": res.used, "disagreement": res.disagreement,
            "head_motion": high_motion,
            "calibrating": self.calibrating,
            "calibrated": self.calib.ready(),
            "calib_progress": self.calib.progress(),
        }

        if nx is None or ny is None:
            out = dict(base)
            out.update({"reason": "uncalibrated", "x": None, "y": None,
                        "cell": None})
            self.last = out
            return out

        # Smoothing: on high-motion frames hold the last smoothed value.
        if high_motion:
            sx = self.sx.s if self.sx.s is not None else nx
            sy = self.sy.s if self.sy.s is not None else ny
        else:
            sx = self.sx.update(nx)
            sy = self.sy.update(ny)

        cell = self.stab.update(
            map_to_cell(sx, sy, self.cfg.grid_cols, self.cfg.grid_rows))

        out = dict(base)
        out.update({"reason": "ok", "x": sx, "y": sy, "cell": cell})
        self.last = out
        return out
