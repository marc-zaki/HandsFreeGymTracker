"""Tunable parameters for the gaze pipeline. All in one place, documented."""

from dataclasses import dataclass


@dataclass
class GazeConfig:
    # --- numeric safety ---
    eps: float = 1e-6                 # smallest safe denominator

    # --- eye quality / blink detection ---
    # openness = (lower_lid_y - upper_lid_y) / eye_width. A wide-open eye is
    # ~0.25-0.5; a blink/closed eye is near 0. Below this -> treat as closed.
    min_openness_ratio: float = 0.15

    # --- per-eye agreement ---
    disagreement_h: float = 0.35      # max |h_right - h_left| before distrust
    disagreement_v: float = 0.35      # max |v_right - v_left| before distrust

    # --- head motion (normalized units; iris-midpoint shift per frame) ---
    head_motion_max: float = 0.08     # above this = frame is low quality

    # --- calibration ---
    calib_buffer: int = 600           # rolling window of recent valid samples
    calib_min_samples: int = 60       # minimum before percentiles are trusted
    calib_min_range: float = 0.02     # P95-P5 below this = treat as zero range

    # --- smoothing ---
    smooth_alpha: float = 0.3         # EMA weight for the newest value (0..1)

    # --- grid ---
    grid_cols: int = 3
    grid_rows: int = 4
    dwell_frames: int = 3             # frames a new cell must persist to switch
