r"""
Offline automated tests for the gaze pipeline (NO camera, NO GUI, NO MediaPipe).

Run from the project root:
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v
or:
    .\.venv\Scripts\python.exe tests\test_gaze.py
"""

import os
import sys
import unittest

# Make engine/ importable so 'gaze' resolves.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "engine")
if ENGINE not in sys.path:
    sys.path.insert(0, ENGINE)

from gazelib.config import GazeConfig
from gazelib.landmarks import RIGHT_EYE, LEFT_EYE
from gazelib.eye_ratios import compute_eye, combine_eyes
from gazelib.calibration import PercentileCalibrator, _percentile
from gazelib.grid import map_to_cell, EMASmoother, CellStabilizer
from gazelib.pipeline import GazePipeline, gaze_event_dict, format_gaze_event
from gazelib.frame_utils import frame_brightness, is_black


# --------------------------------------------------------------------------
# Helpers: build synthetic landmark dicts with known geometry.
# For an eye, horizontal ratio h and vertical ratio v are produced exactly.
# --------------------------------------------------------------------------
def make_eye_points(eye, x_left, width, upper_y, openness, h, v):
    """Return {index: (x, y)} for one eye giving exactly ratios (h, v)."""
    x_right = x_left + width
    height = openness * width
    lower_y = upper_y + height
    iris_x = x_left + h * width
    iris_y = upper_y + v * height
    mid_y = upper_y + height / 2.0
    return {
        eye["iris"]: (iris_x, iris_y),
        eye["corner_a"]: (x_left, mid_y),
        eye["corner_b"]: (x_right, mid_y),
        eye["upper"]: (iris_x, upper_y),
        eye["lower"]: (iris_x, lower_y),
    }


def make_face(h_r=0.5, v_r=0.5, h_l=0.5, v_l=0.5,
              open_r=0.3, open_l=0.3):
    """Two-eye synthetic landmark dict."""
    pts = {}
    pts.update(make_eye_points(RIGHT_EYE, 0.30, 0.20, 0.40, open_r, h_r, v_r))
    pts.update(make_eye_points(LEFT_EYE, 0.55, 0.20, 0.40, open_l, h_l, v_l))
    return pts


class TestEyeRatios(unittest.TestCase):
    def test_horizontal_ratio(self):
        r = compute_eye(make_face(h_r=0.25), RIGHT_EYE)
        self.assertTrue(r.valid)
        self.assertAlmostEqual(r.h, 0.25, places=6)

    def test_vertical_ratio(self):
        r = compute_eye(make_face(v_r=0.75), RIGHT_EYE)
        self.assertTrue(r.valid)
        self.assertAlmostEqual(r.v, 0.75, places=6)

    def test_center_ratio(self):
        c = combine_eyes(make_face(0.5, 0.5, 0.5, 0.5))
        self.assertTrue(c.valid)
        self.assertAlmostEqual(c.h, 0.5, places=6)
        self.assertAlmostEqual(c.v, 0.5, places=6)
        self.assertEqual(c.used, "both")

    def test_zero_width_invalid_denominator(self):
        # Make both corners share the same x -> width 0.
        pts = make_face()
        pts[RIGHT_EYE["corner_a"]] = (0.4, 0.4)
        pts[RIGHT_EYE["corner_b"]] = (0.4, 0.4)
        r = compute_eye(pts, RIGHT_EYE)
        self.assertFalse(r.valid)
        self.assertEqual(r.reason, "zero_width")
        self.assertIsNone(r.h)

    def test_blink_closed_eye(self):
        # openness below threshold -> closed; vertical ratio None.
        r = compute_eye(make_face(open_r=0.02), RIGHT_EYE)
        self.assertFalse(r.valid)
        self.assertEqual(r.reason, "closed")
        self.assertIsNone(r.v)
        self.assertIsNotNone(r.h)   # horizontal may still exist

    def test_disagreement_uses_single_eye(self):
        c = combine_eyes(make_face(h_r=0.1, h_l=0.9))   # 0.8 gap
        self.assertTrue(c.valid)
        self.assertTrue(c.disagreement)
        self.assertIn(c.used, ("right", "left"))

    def test_single_eye_fallback(self):
        # Right eye closed, left open -> use left.
        c = combine_eyes(make_face(open_r=0.02, h_l=0.3, v_l=0.6))
        self.assertTrue(c.valid)
        self.assertEqual(c.used, "left")
        self.assertAlmostEqual(c.h, 0.3, places=6)

    def test_both_invalid(self):
        c = combine_eyes(make_face(open_r=0.01, open_l=0.01))
        self.assertFalse(c.valid)
        self.assertEqual(c.used, "none")


class TestCalibration(unittest.TestCase):
    def setUp(self):
        self.cfg = GazeConfig(calib_min_samples=10, calib_buffer=100)
        self.cal = PercentileCalibrator(self.cfg)

    def test_insufficient_samples_returns_none(self):
        for _ in range(5):
            self.cal.add_sample(0.4, 0.4)
        self.assertIsNone(self.cal.normalize_x(0.4))
        self.assertFalse(self.cal.ready())

    def test_p5_p95_normalization(self):
        # Spread samples 0.0 .. 1.0 so P5~0.05, P95~0.95.
        for i in range(101):
            self.cal.add_sample(i / 100.0, i / 100.0)
        self.assertTrue(self.cal.ready())
        mid = self.cal.normalize_x(0.5)
        self.assertAlmostEqual(mid, 0.5, delta=0.05)
        # Below P5 clamps to 0, above P95 clamps to 1.
        self.assertEqual(self.cal.normalize_x(-1.0), 0.0)
        self.assertEqual(self.cal.normalize_x(2.0), 1.0)

    def test_zero_range_returns_neutral(self):
        for _ in range(20):
            self.cal.add_sample(0.42, 0.42)   # no spread
        self.assertEqual(self.cal.normalize_x(0.42), 0.5)

    def test_percentile_helper(self):
        s = [0.0, 0.25, 0.5, 0.75, 1.0]
        self.assertAlmostEqual(_percentile(s, 0), 0.0)
        self.assertAlmostEqual(_percentile(s, 100), 1.0)
        self.assertAlmostEqual(_percentile(s, 50), 0.5)

    def test_progress(self):
        self.assertAlmostEqual(self.cal.progress(), 0.0)
        for _ in range(5):
            self.cal.add_sample(0.4, 0.4)
        self.assertAlmostEqual(self.cal.progress(), 0.5)


class TestGrid(unittest.TestCase):
    def test_top_left_and_bottom_right(self):
        self.assertEqual(map_to_cell(0.0, 0.0), 0)
        self.assertEqual(map_to_cell(0.999, 0.999), 11)
        self.assertEqual(map_to_cell(1.0, 1.0), 11)   # clamp, not 12+

    def test_all_12_cells_reachable(self):
        seen = set()
        for row in range(4):
            for col in range(3):
                nx = (col + 0.5) / 3.0
                ny = (row + 0.5) / 4.0
                seen.add(map_to_cell(nx, ny))
        self.assertEqual(seen, set(range(12)))

    def test_clamp_negative_and_over(self):
        self.assertEqual(map_to_cell(-5.0, -5.0), 0)
        self.assertEqual(map_to_cell(5.0, 5.0), 11)


class TestSmoothing(unittest.TestCase):
    def test_ema_moves_toward_value(self):
        s = EMASmoother(alpha=0.5)
        self.assertEqual(s.update(1.0), 1.0)     # first value adopted
        v = s.update(0.0)
        self.assertTrue(0.0 < v < 1.0)           # moves partway
        self.assertAlmostEqual(v, 0.5, places=6)

    def test_ema_holds_on_none(self):
        s = EMASmoother(alpha=0.5)
        s.update(0.7)
        self.assertEqual(s.update(None), 0.7)


class TestDwellHysteresis(unittest.TestCase):
    def test_does_not_switch_before_dwell(self):
        st = CellStabilizer(dwell_frames=3)
        self.assertEqual(st.update(5), 5)        # first adopts
        self.assertEqual(st.update(6), 5)        # 1st differing frame: hold
        self.assertEqual(st.update(6), 5)        # 2nd: still hold
        self.assertEqual(st.update(6), 6)        # 3rd: now switch

    def test_flicker_resets_counter(self):
        st = CellStabilizer(dwell_frames=3)
        st.update(0)
        st.update(1)      # candidate 1, count 1
        st.update(2)      # candidate switched to 2, count 1
        self.assertEqual(st.current, 0)   # never reached dwell -> unchanged


class TestFrameUtils(unittest.TestCase):
    def test_black_and_bright(self):
        import numpy as np
        black = np.zeros((4, 4, 3), dtype=np.uint8)
        bright = np.full((4, 4, 3), 200, dtype=np.uint8)
        self.assertTrue(is_black(black))
        self.assertFalse(is_black(bright))

    def test_none_frame_is_black(self):
        self.assertTrue(is_black(None))
        self.assertEqual(frame_brightness(None), -1.0)


class TestPipeline(unittest.TestCase):
    def test_missing_face(self):
        p = GazePipeline()
        out = p.process(None)
        self.assertFalse(out["valid"])
        self.assertEqual(out["reason"], "no_face")

    def test_both_invalid_frame(self):
        p = GazePipeline()
        out = p.process(make_face(open_r=0.01, open_l=0.01))
        self.assertFalse(out["valid"])

    def test_uncalibrated_then_calibrated(self):
        cfg = GazeConfig(calib_min_samples=10, head_motion_max=10.0,
                         smooth_alpha=1.0, dwell_frames=1)
        p = GazePipeline(cfg)

        # Before calibration: valid eyes but no cell yet.
        out = p.process(make_face(0.5, 0.5, 0.5, 0.5))
        self.assertTrue(out["valid"])
        self.assertEqual(out["reason"], "uncalibrated")
        self.assertIsNone(out["cell"])

        # Calibrate with a spread of gaze positions.
        p.start_calibration()
        for i in range(60):
            frac = (i % 11) / 10.0
            p.process(make_face(frac, frac, frac, frac))
        p.stop_calibration()
        self.assertTrue(p.is_calibrated())

        # Now a centre gaze should give a valid cell in range.
        out = p.process(make_face(0.5, 0.5, 0.5, 0.5))
        self.assertTrue(out["valid"])
        self.assertIsNotNone(out["cell"])
        self.assertIn(out["cell"], range(12))

        # Corners map to the extreme cells.
        tl = p.process(make_face(0.0, 0.0, 0.0, 0.0))
        self.assertEqual(tl["cell"], 0)
        br = p.process(make_face(1.0, 1.0, 1.0, 1.0))
        self.assertEqual(br["cell"], 11)

    def test_event_dict_matches_contract(self):
        import json
        res = {"valid": True, "x": 0.4213, "y": 0.5501, "cell": 4}
        ev = gaze_event_dict(res)
        # Exact Phase IV contract: only type, x, y, cell.
        self.assertEqual(set(ev.keys()), {"type", "x", "y", "cell"})
        self.assertEqual(ev["type"], "gaze")
        self.assertEqual(ev["x"], 0.421)      # rounded to 3 dp
        self.assertEqual(ev["y"], 0.55)
        self.assertEqual(ev["cell"], 4)
        self.assertIsInstance(ev["cell"], int)
        # JSON-serializable exactly like the hub sends it.
        self.assertEqual(json.loads(json.dumps(ev)), ev)
        # Not ready -> no event.
        self.assertIsNone(gaze_event_dict({"x": None, "cell": None}))
        self.assertIsNone(gaze_event_dict(None))

    def test_debug_string_still_works(self):
        s = format_gaze_event({"x": 0.421, "y": 0.55, "cell": 4})
        self.assertIn("gaze", s)
        self.assertIn("cell: 4", s)

    def test_single_eye_in_pipeline(self):
        cfg = GazeConfig(calib_min_samples=5, head_motion_max=10.0)
        p = GazePipeline(cfg)
        # Right eye closed throughout; left open -> should still work.
        p.start_calibration()
        for i in range(30):
            frac = (i % 11) / 10.0
            p.process(make_face(open_r=0.01, h_l=frac, v_l=frac))
        p.stop_calibration()
        out = p.process(make_face(open_r=0.01, h_l=0.5, v_l=0.5))
        self.assertTrue(out["valid"])
        self.assertEqual(out["used"], "left")


if __name__ == "__main__":
    unittest.main(verbosity=2)
