"""
Gaze-tracking pipeline package for the HCI project.

Modular pieces, each independently testable WITHOUT a camera:
  config       - tunable thresholds (GazeConfig)
  landmarks    - verified MediaPipe landmark indices + coordinate helper
  frame_utils  - pure frame checks (brightness / black detection)
  eye_ratios   - per-eye horizontal/vertical ratios + quality checks
  calibration  - P5/P95 percentile self-calibration (range normalization)
  grid         - 3x4 grid mapping, EMA smoothing, dwell/hysteresis stabilizer
  pipeline     - GazePipeline tying it together -> gaze {x, y, cell}

Camera + MediaPipe live capture lives in engine/run_gaze.py, kept separate
from these pure-logic modules so they can be unit-tested offline.
"""

from .config import GazeConfig
from .pipeline import GazePipeline, gaze_event_dict, format_gaze_event

__all__ = ["GazeConfig", "GazePipeline", "gaze_event_dict", "format_gaze_event"]
