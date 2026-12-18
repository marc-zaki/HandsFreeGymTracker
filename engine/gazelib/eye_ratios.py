"""
Per-eye iris ratios and quality checks.

Horizontal ratio: 0 = iris at the image-left corner, 1 = image-right corner.
Vertical ratio:   0 = iris at the upper eyelid, 1 = at the lower eyelid.
Boundaries use min/max coordinates, so a ratio can never go negative from a
swapped point, and the result is independent of mirroring.
"""

from dataclasses import dataclass
from typing import Optional

from .config import GazeConfig
from .landmarks import RIGHT_EYE, LEFT_EYE, get_xy


@dataclass
class EyeResult:
    valid: bool            # usable for BOTH axes?
    reason: str
    h: Optional[float]     # horizontal ratio (may exist even if eye "closed")
    v: Optional[float]     # vertical ratio (None if closed/blink)
    openness: float        # height / width
    width: float
    height: float


@dataclass
class CombinedResult:
    valid: bool
    reason: str
    h: Optional[float]
    v: Optional[float]
    used: str              # "both" | "right" | "left" | "none"
    disagreement: bool


def compute_eye(landmarks, eye, cfg=None):
    """Compute one eye's horizontal/vertical ratios with safety checks."""
    cfg = cfg or GazeConfig()

    ix, iy = get_xy(landmarks, eye["iris"])
    ax, _ay = get_xy(landmarks, eye["corner_a"])
    bx, _by = get_xy(landmarks, eye["corner_b"])
    _ux, uy = get_xy(landmarks, eye["upper"])
    _lx, ly = get_xy(landmarks, eye["lower"])

    x_left, x_right = min(ax, bx), max(ax, bx)
    width = x_right - x_left

    upper_y, lower_y = min(uy, ly), max(uy, ly)   # upper lid has the smaller y
    height = lower_y - upper_y

    # Invalid horizontal denominator -> cannot compute anything.
    if width <= cfg.eps:
        return EyeResult(False, "zero_width", None, None, 0.0, width, height)

    h = (ix - x_left) / width
    openness = height / width

    # Closed eye / blink: vertical ratio is unreliable (denominator ~0).
    if height <= cfg.eps or openness < cfg.min_openness_ratio:
        return EyeResult(False, "closed", h, None, openness, width, height)

    v = (iy - upper_y) / height
    return EyeResult(True, "ok", h, v, openness, width, height)


def combine_eyes(landmarks, cfg=None):
    """Combine both eyes into one (h, v) with fallback + disagreement logic."""
    cfg = cfg or GazeConfig()

    r = compute_eye(landmarks, RIGHT_EYE, cfg)
    l = compute_eye(landmarks, LEFT_EYE, cfg)

    if r.valid and l.valid:
        dh = abs(r.h - l.h)
        dv = abs(r.v - l.v)
        if dh > cfg.disagreement_h or dv > cfg.disagreement_v:
            # Distrust the average; keep the eye that is more open (steadier).
            best = r if r.openness >= l.openness else l
            used = "right" if best is r else "left"
            return CombinedResult(True, "disagreement_single_eye",
                                  best.h, best.v, used, True)
        return CombinedResult(True, "both",
                              (r.h + l.h) / 2.0, (r.v + l.v) / 2.0, "both", False)

    # Single-eye fallback when only one eye is reliable.
    if r.valid:
        return CombinedResult(True, "single_right", r.h, r.v, "right", False)
    if l.valid:
        return CombinedResult(True, "single_left", l.h, l.v, "left", False)

    return CombinedResult(False, "both_invalid", None, None, "none", False)
